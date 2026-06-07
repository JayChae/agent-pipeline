"""그래프(UI가 내놓는 {nodes, edges} JSON)를 실행 전에 다루는 순수 함수 모음.

설계 근거: Architecture.md §7(graph.py: validate_graph·topo_sort·gather_upstream_outputs).
여기엔 DB도 async도 없다 — 그래프 dict만 받아 검사·정렬·상류수집을 한다. 덕분에
테스트하기 쉽고, executor(§7)는 이 함수들을 조립만 한다.

노드/엣지 모양(React Flow `toObject()`):
    node = {"id": str, "type": "input"|"agent"|"output", "data": {...}}
    edge = {"id": str, "source": <node id>, "target": <node id>}
"""

from app.agent_factory import NodeDeps
from app.tools import TOOL_REGISTRY

# 노드 타입 문자열을 한곳에서 정의(오타로 조용히 안 맞는 일 방지).
INPUT, AGENT, OUTPUT = "input", "agent", "output"

# 노드 타입의 기본 표시 이름 — Input/Output 노드는 보통 data.label이 없어, 로그(실행 기록)에서
# UUID 대신 보여줄 사람이 읽을 이름의 폴백이다(Agent는 자기 data.label을 쓴다).
NODE_TYPE_LABELS = {INPUT: "입력", OUTPUT: "결과"}


def node_label(node: dict) -> str:
    """실행 기록에 박제할 노드의 표시 이름 — data.label > 타입 기본값 > id 순으로 고른다.

    실행하는 '그 순간'의 이름을 이벤트에 함께 적어, 나중에 그래프가 바뀌어도(이름 변경·노드 삭제·
    파이프라인 삭제) 그 실행의 이름이 그대로 유지되게 한다. 로그는 과거 기록이므로 현재 그래프로
    번역하지 않는다(번역하면 옛 실행을 '지금'의 이름으로 왜곡하게 됨).
    """
    data = node.get("data") or {}
    return data.get("label") or NODE_TYPE_LABELS.get(node["type"]) or node["id"]

# 입력은 자유 텍스트 한 덩어리로 통일했다(단순화 v3 — Simplification-Proposal.md).
# 그래서 입력 양식(inputSchema)·타입 검증이 없다 — build_deps가 이 키 하나만 읽는다.
# 실행 입력의 약속된 키 — 프론트(Playground)가 쓰고 build_deps가 읽는 양면 계약(프론트 constants.ts RUNTIME_INPUT_KEY와 값이 일치해야 함).
RUNTIME_INPUT_KEY = "input"


def _nodes_of_type(nodes: list, node_type: str) -> list[dict]:
    """nodes 중 주어진 type인 노드만 (망가진 항목은 건너뜀). validate_graph가 쓴다."""
    return [n for n in nodes if isinstance(n, dict) and n.get("type") == node_type]


def find_output_node(graph: dict) -> dict:
    """type==output 인 노드 1개를 반환."""
    return next(n for n in graph["nodes"] if n["type"] == OUTPUT)


def validate_graph(graph: dict) -> None:
    """실행 전 최소 검증(§7). 위반 시 사람이 읽을 ValueError를 던진다.

    - 빈 그래프 거부
    - Input 정확히 1개, Output 정확히 1개
    - Agent 노드 label 고유성(겹치면 fan-in 상류 출력이 조용히 덮어써짐 → §4·§7)
    - Agent 노드 model 필수(없으면 실행 시 KeyError → 미리 명확히 거부)
    - Agent 노드 tools id가 백엔드 레지스트리(TOOL_REGISTRY)에 있는지(어긋나면 조용히 빠짐 → 미리 거부)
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

    # Agent 노드 검사 — 한 번 거른 뒤(agents) 두 규칙을 차례로 확인한다.
    agents = [n for n in nodes if n["type"] == AGENT]
    # ① label 고유성: upstream을 label로 키잉하므로 중복은 fan-in 출력을 조용히 덮어쓴다(§4·§7).
    seen = set()
    for n in agents:
        label = (n.get("data") or {}).get("label")
        if label in seen:
            raise ValueError(f"Agent 노드 label이 중복됩니다: {label!r} (label은 고유해야 함)")
        seen.add(label)
    # ② model 필수 + ③ tools id 유효성 — 둘 다 노드별 검사라 한 루프에서 본다.
    for n in agents:
        data = n.get("data") or {}
        # ② model 필수: 없으면 실행 시 build_agent가 data["model"] KeyError로 죽어 불친절한
        #    메시지로 run이 error 마감된다 → 곧 비개발자가 노드를 조립하므로 미리 거부(§4·§7).
        if not data.get("model"):
            raise ValueError(f"Agent 노드에 model이 없습니다 (label={data.get('label')!r})")
        # ③ tools id가 백엔드 TOOL_REGISTRY에 있는지: 프런트 TOOL_OPTIONS와 어긋나면(이름 변경·오타)
        #    build_agent가 그 도구를 조용히 빼버려 결과가 말없이 달라진다 → model 검사와 같은 취지로 미리 거부.
        tools = data.get("tools")
        if isinstance(tools, list):
            for tool_id in tools:
                if tool_id not in TOOL_REGISTRY:
                    raise ValueError(
                        f"Agent 노드에 알 수 없는 도구가 있습니다: {tool_id!r} (label={data.get('label')!r})"
                    )

    # 모든 엣지의 양끝이 실제 노드를 가리키는지 — 끊긴 엣지(노드 삭제 후 남은 선)는
    # topo_sort/gather_upstream에서 알 수 없는 KeyError로 죽으므로 여기서 먼저 막는다.
    node_ids = {n["id"] for n in nodes}
    for e in edges:
        for end in (e["source"], e["target"]):
            if end not in node_ids:
                raise ValueError(f"엣지가 존재하지 않는 노드를 가리킵니다: {end!r}")


def graph_error(graph: dict) -> str | None:
    """validate_graph를 '오류 문자열 or None' 모양으로 감싼다(HTTP 입구용 어댑터).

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
    반환: {agentLabel: 그 노드 출력 텍스트(str)}. fan-in이면 여러 개.
    """
    upstream: dict[str, str] = {}
    for e in edges:
        if e["target"] != node["id"]:
            continue
        src = nodes_by_id[e["source"]]
        out = outputs.get(src["id"])
        # Agent 출력만 모은다(이제 항상 텍스트 str) → None만 제외(Input 출력은 None이라 자동 제외).
        if src["type"] == AGENT and out is not None:
            upstream[src["data"].get("label")] = out
    return upstream


def build_deps(inputs: dict) -> NodeDeps:
    """실행 입력(inputs)을 NodeDeps로 만드는 seam(§7).

    입력은 자유 텍스트 한 덩어리다(단순화 v3) — 약속된 키(RUNTIME_INPUT_KEY)에서 읽는다.
    문자열이 아니거나 없으면 빈 문자열로 둔다(크래시 방지).
    """
    text = inputs.get(RUNTIME_INPUT_KEY)
    return NodeDeps(input_text=text if isinstance(text, str) else "", upstream={})
