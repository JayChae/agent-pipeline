"""그래프(UI가 내놓는 {nodes, edges} JSON)를 실행 전에 다루는 순수 함수 모음.

설계 근거: Architecture.md §7(graph.py: validate_graph·topo_sort·gather_upstream_outputs).
여기엔 DB도 async도 없다 — 그래프 dict만 받아 검사·정렬·상류수집을 한다. 덕분에
테스트하기 쉽고, executor(§7)는 이 함수들을 조립만 한다.

노드/엣지 모양(React Flow `toObject()`):
    node = {"id": str, "type": "input"|"agent"|"output", "data": {...}}
    edge = {"id": str, "source": <node id>, "target": <node id>}
"""

from app.agent_factory import NodeDeps, question_id_of, question_text_of

# 노드 타입 문자열을 한곳에서 정의(오타로 조용히 안 맞는 일 방지).
INPUT, AGENT, OUTPUT = "input", "agent", "output"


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
    """
    nodes = graph["nodes"]
    edges = graph["edges"]
    if not nodes:
        raise ValueError("그래프가 비어 있습니다 (노드가 하나도 없음)")

    inputs = [n for n in nodes if n["type"] == INPUT]
    outputs = [n for n in nodes if n["type"] == OUTPUT]
    if len(inputs) != 1:
        raise ValueError(f"Input 노드는 정확히 1개여야 합니다 (현재 {len(inputs)}개)")
    if len(outputs) != 1:
        raise ValueError(f"Output 노드는 정확히 1개여야 합니다 (현재 {len(outputs)}개)")

    # Agent label 고유성: upstream을 label로 키잉하므로 중복은 출력 덮어쓰기를 부른다.
    labels = [n["data"].get("label") for n in nodes if n["type"] == AGENT]
    seen = set()
    for label in labels:
        if label in seen:
            raise ValueError(f"Agent 노드 label이 중복됩니다: {label!r} (label은 고유해야 함)")
        seen.add(label)

    # 모든 엣지의 양끝이 실제 노드를 가리키는지 — 끊긴 엣지(노드 삭제 후 남은 선)는
    # topo_sort/gather_upstream에서 알 수 없는 KeyError로 죽으므로 여기서 먼저 막는다.
    node_ids = {n["id"] for n in nodes}
    for e in edges:
        for end in (e["source"], e["target"]):
            if end not in node_ids:
                raise ValueError(f"엣지가 존재하지 않는 노드를 가리킵니다: {end!r}")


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

    Input 노드 출력(None)은 제외 — 질문지·답변은 이미 deps로 주입되므로 중복 방지.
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
    """Input 노드 + 실행 답변(inputs)을 NodeDeps로 정규화하는 seam(§7).

    - questionnaire를 정규 계약 {id, question}로 통일(UI 표기 {questionId,questionText}도 수용).
    - 답변은 Input 노드의 샘플 답변 위에 실행 답변(inputs["answers"])을 덮어쓴다(실행 답변 우선, §4).
    """
    data = input_node["data"]
    questionnaire = [
        {"id": question_id_of(q), "question": question_text_of(q)}
        for q in data.get("questionnaire", [])
    ]
    answers = {**data.get("answers", {}), **inputs.get("answers", {})}
    return NodeDeps(questionnaire=questionnaire, answers=answers, upstream={})
