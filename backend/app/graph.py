"""그래프(UI가 내놓는 {nodes, edges} JSON)를 실행 전에 다루는 순수 함수 모음.

설계 근거: Architecture.md §7(graph.py: validate_graph·topo_sort·gather_upstream_outputs).
여기엔 DB도 async도 없다 — 그래프 dict만 받아 검사·정렬·상류수집을 한다. 덕분에
테스트하기 쉽고, executor(§7)는 이 함수들을 조립만 한다.

노드/엣지 모양(React Flow `toObject()`):
    node = {"id": str, "type": "input"|"agent"|"output", "data": {...}}
    edge = {"id": str, "source": <node id>, "target": <node id>}
"""

import jsonschema

from app.agent_factory import NodeDeps

# 노드 타입 문자열을 한곳에서 정의(오타로 조용히 안 맞는 일 방지).
INPUT, AGENT, OUTPUT = "input", "agent", "output"

# 입력 타입(§4-1) → JSON Schema 조각. json은 제약 없음({})이라 어떤 JSON이든 허용한다.
# 타입을 더 늘릴 땐(file·select 등) 이 표에 한 줄만 추가한다 — validate_graph가 이 목록(허용
# 목록)으로 미지의 타입을 거부하므로, 표에 없는 타입이 조용히 무검증으로 통과되지 않는다.
_TYPE_TO_JSONSCHEMA: dict[str, dict] = {
    "text": {"type": "string"},
    "paragraph": {"type": "string"},
    "number": {"type": "number"},
    "boolean": {"type": "boolean"},
    "json": {},
}
ALLOWED_INPUT_TYPES = frozenset(_TYPE_TO_JSONSCHEMA)   # 허용된 입력 타입 목록


def _check_type_table() -> None:
    """_TYPE_TO_JSONSCHEMA의 각 조각이 올바른 JSON Schema인지 import 시 1회 검증한다.

    개발 측 실수(잘못된 조각)를 앱 시작 때 바로 표면화한다. 표가 올바름이 보장되므로
    validate_inputs는 요청마다 check_schema를 다시 할 필요가 없다(요청 경로에서 낭비 제거).
    """
    for frag in _TYPE_TO_JSONSCHEMA.values():
        jsonschema.Draft202012Validator.check_schema(frag)


_check_type_table()


def _nodes_of_type(nodes: list, node_type: str) -> list[dict]:
    """nodes 중 주어진 type인 노드만 (망가진 항목은 건너뜀). validate_graph·validate_inputs 공용."""
    return [n for n in nodes if isinstance(n, dict) and n.get("type") == node_type]


def _input_schema(input_node: dict) -> list[dict]:
    """Input 노드의 inputSchema 필드 목록. 없거나 null·리스트가 아니면 []로 안전 처리(공용 접근자)."""
    data = input_node.get("data")
    fields = data.get("inputSchema") if isinstance(data, dict) else None
    return fields if isinstance(fields, list) else []


def find_input_node(graph: dict) -> dict:
    """type==input 인 노드 1개를 반환(validate_graph가 1개임을 보장한 뒤 호출)."""
    return next(n for n in graph["nodes"] if n["type"] == INPUT)


def find_output_node(graph: dict) -> dict:
    """type==output 인 노드 1개를 반환."""
    return next(n for n in graph["nodes"] if n["type"] == OUTPUT)


def validate_graph(graph: dict) -> None:
    """실행 전 최소 검증(§7). 위반 시 사람이 읽을 ValueError를 던진다.

    - 빈 그래프 거부
    - Input 정확히 1개, Output 정확히 1개
    - Agent 노드 label 고유성(겹치면 fan-in 상류 출력이 조용히 덮어써짐 → §4·§7)
    - Agent 노드 model 필수(없으면 실행 시 KeyError → 미리 명확히 거부)
    """
    nodes = graph["nodes"]
    edges = graph["edges"]
    if not nodes:
        raise ValueError("그래프가 비어 있습니다 (노드가 하나도 없음)")

    inputs = _nodes_of_type(nodes, INPUT)
    outputs = _nodes_of_type(nodes, OUTPUT)
    if len(inputs) != 1:
        raise ValueError(f"Input 노드는 정확히 1개여야 합니다 (현재 {len(inputs)}개)")
    if len(outputs) != 1:
        raise ValueError(f"Output 노드는 정확히 1개여야 합니다 (현재 {len(outputs)}개)")

    # Input 필드의 type은 허용 목록(ALLOWED_INPUT_TYPES) 안에 있어야 한다(§4-1). 미지/누락 타입을
    # 조용히 무검증으로 통과시키지 않고 여기서 명확한 ValueError로 거부한다(타입 없음=None도 거부).
    for f in _input_schema(inputs[0]):
        if isinstance(f, dict) and f.get("type") not in ALLOWED_INPUT_TYPES:
            raise ValueError(
                f"알 수 없는 입력 타입입니다: {f.get('type')!r} (허용: {sorted(ALLOWED_INPUT_TYPES)})"
            )

    # Agent 노드 검사 — 한 번 거른 뒤(agents) 두 규칙을 차례로 확인한다.
    agents = [n for n in nodes if n["type"] == AGENT]
    # ① label 고유성: upstream을 label로 키잉하므로 중복은 fan-in 출력을 조용히 덮어쓴다(§4·§7).
    seen = set()
    for n in agents:
        label = (n.get("data") or {}).get("label")
        if label in seen:
            raise ValueError(f"Agent 노드 label이 중복됩니다: {label!r} (label은 고유해야 함)")
        seen.add(label)
    # ② model 필수: 없으면 실행 시 build_agent가 data["model"] KeyError로 죽어 불친절한
    #    메시지로 run이 error 마감된다 → 곧 비개발자가 노드를 조립하므로 미리 거부(§4·§7).
    for n in agents:
        data = n.get("data") or {}
        if not data.get("model"):
            raise ValueError(f"Agent 노드에 model이 없습니다 (label={data.get('label')!r})")

    # 모든 엣지의 양끝이 실제 노드를 가리키는지 — 끊긴 엣지(노드 삭제 후 남은 선)는
    # topo_sort/gather_upstream에서 알 수 없는 KeyError로 죽으므로 여기서 먼저 막는다.
    node_ids = {n["id"] for n in nodes}
    for e in edges:
        for end in (e["source"], e["target"]):
            if end not in node_ids:
                raise ValueError(f"엣지가 존재하지 않는 노드를 가리킵니다: {end!r}")


def graph_error(graph: dict) -> str | None:
    """validate_graph를 '오류 문자열 or None' 모양으로 감싼다(validate_inputs와 같은 형태).

    구조가 잘못됐으면 사람이 읽을 오류 문자열, 정상이면 None을 돌려준다(예외를 안 던짐).
    /runs/start 게이트가 이걸 받아 422로 변환한다 — validate_graph의 ValueError가 워커
    스레드를 넘어 500으로 새는 걸 여기 한곳에서 막는다. 검증 '규칙'은 여전히 validate_graph
    한곳에만 있다(불변식 ⑤). 이건 HTTP 입구용 얇은 어댑터일 뿐이고, execute()는 그대로
    raise하는 validate_graph를 직접 쓴다(§13 워커 자기방어).
    """
    try:
        validate_graph(graph)
    except ValueError as e:
        return str(e)
    return None


def topo_sort(nodes: list[dict], edges: list[dict]) -> list[dict]:
    """Kahn 알고리즘으로 위상정렬한 노드 리스트를 반환. 사이클이면 ValueError(§7).

    위상정렬 = 화살표(엣지) 방향을 어기지 않게 노드를 한 줄로 세우는 것.
    """
    nodes_by_id = {n["id"]: n for n in nodes}
    # 각 노드로 들어오는 엣지 수(indegree)와, 각 노드에서 나가는 이웃 목록.
    indegree = {n["id"]: 0 for n in nodes}
    successors: dict[str, list[str]] = {n["id"]: [] for n in nodes}
    for e in edges:
        successors[e["source"]].append(e["target"])
        indegree[e["target"]] += 1

    # indegree 0(들어오는 화살표 없음)부터 꺼내며, 뺀 노드의 이웃 indegree를 줄인다.
    queue = [nid for nid, d in indegree.items() if d == 0]
    order: list[dict] = []
    while queue:
        nid = queue.pop(0)
        order.append(nodes_by_id[nid])
        for nxt in successors[nid]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)

    if len(order) != len(nodes):
        # 다 못 빼고 남았다 = 서로 물고 도는 고리(사이클)가 있다.
        raise ValueError("그래프에 사이클이 있어 실행할 수 없습니다 (DAG가 아님)")
    return order


def gather_upstream_outputs(
    node: dict, edges: list[dict], outputs: dict, nodes_by_id: dict
) -> dict:
    """이 노드의 직속 상류(들어오는 엣지의 출발 노드) 중 Agent 출력만 모은다(§4·§7).

    Input 노드 출력(None)은 제외 — 입력은 이미 deps로 주입되므로 중복 방지.
    반환: {agentLabel: 그 노드 출력 dict}. fan-in이면 여러 개.
    """
    upstream: dict[str, dict] = {}
    for e in edges:
        if e["target"] != node["id"]:
            continue
        src = nodes_by_id[e["source"]]
        out = outputs.get(src["id"])
        # Agent 출력만 모은다. out은 dict(스키마 출력)일 수도, str(스키마 없는 텍스트
        # 출력, §4)일 수도 있다 → None만 제외(Input 출력은 None이라 자동 제외).
        if src["type"] == AGENT and out is not None:
            upstream[src["data"].get("label")] = out
    return upstream


def build_deps(input_node: dict, inputs: dict) -> NodeDeps:
    """Input 노드 + 실행 입력(inputs)을 NodeDeps로 만드는 seam(§7).

    - input_schema는 Input 노드 데이터를 그대로 사용(정규화 불필요).
    - 값은 Input 노드의 샘플 입력 위에 실행 입력을 덮어쓴다(실행값 우선, §4).
    """
    data = input_node["data"]
    schema = data.get("inputSchema") or []          # 키가 없거나 JSON null이어도 [] 보장
    merged = {**(data.get("sampleInputs") or {}), **inputs}
    return NodeDeps(inputs=merged, input_schema=schema, upstream={})


def schema_from_fields(fields: list[dict]) -> dict:
    """Input 노드의 inputSchema([{id,label,type,required}])를 JSON Schema(object)로 변환(§4-1).

    /runs/start가 이 스키마로 들어온 입력을 검증해 잘못된 타입·필수 누락을 422로 거부한다.
    표에 없는 type은 제약 없음({})으로 둔다(여기선 안전한 폴백 — 미지 타입의 진짜 거부는
    validate_graph가 ALLOWED_INPUT_TYPES로 담당한다).
    """
    properties: dict[str, dict] = {}
    required: list[str] = []
    for f in fields:
        if not isinstance(f, dict):                 # 망가진 필드 항목(문자열 등)은 건너뜀
            continue
        fid = f.get("id")
        if not isinstance(fid, str) or not fid:     # id가 비었거나 문자열이 아니면 키로 못 씀
            continue
        properties[fid] = _TYPE_TO_JSONSCHEMA.get(f.get("type"), {})
        if f.get("required"):
            required.append(fid)
    schema: dict = {"type": "object", "properties": properties}
    if required:                                     # 빈 required는 넣지 않는다(불필요한 키 제거)
        schema["required"] = required
    return schema


def validate_inputs(graph: dict, inputs: dict) -> str | None:
    """들어온 inputs가 Input 노드 inputSchema와 맞는지 검사(§4-1, 입력계약).

    맞으면 None, 어긋나면 사람이 읽을 오류 문자열을 돌려준다(예외는 안 던짐 — runs.py가 422로 변환).
    그래프가 구조적으로 망가졌으면(노드/스키마 모양 이상) 검증을 건너뛴다(None) — 그 경우는
    실행 시 validate_graph가 명확한 ValueError로 거부하므로, 여기서 500을 내지 않는다.
    (스키마 조각의 유효성은 _check_type_table이 import 시 보장하므로 여기선 다시 안 본다.)
    """
    if not isinstance(graph, dict) or not isinstance(graph.get("nodes"), list):
        return None
    input_nodes = _nodes_of_type(graph["nodes"], INPUT)
    if len(input_nodes) != 1:
        return None
    schema = schema_from_fields(_input_schema(input_nodes[0]))
    try:
        jsonschema.Draft202012Validator(schema).validate(inputs)
    except jsonschema.ValidationError as e:
        # e.json_path = 어긋난 위치(예: '$.q1'), e.message = 사유. 호출자가 보낸 큰 값이 그대로
        # 응답에 반향되지 않게 길이를 자른다.
        reason = e.message if len(e.message) <= 200 else e.message[:200] + "…"
        return f"입력이 양식과 맞지 않습니다 ({e.json_path}): {reason}"
    return None
