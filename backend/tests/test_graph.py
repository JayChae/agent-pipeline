"""graph.py 단위 검증 — 검증·위상정렬·상류수집·deps정규화가 규칙대로 도는지(§7)."""

import pytest

from app.graph import (
    build_deps,
    gather_upstream_outputs,
    topo_sort,
    validate_graph,
)


def _graph(nodes, edges):
    return {"nodes": nodes, "edges": edges}


# --- validate_graph ---------------------------------------------------------

def test_validate_rejects_empty_graph():
    with pytest.raises(ValueError, match="비어"):
        validate_graph(_graph([], []))


def test_validate_requires_one_input_one_output():
    nodes = [{"id": "a", "type": "agent", "data": {"label": "A"}}]  # input/output 없음
    with pytest.raises(ValueError, match="Input"):
        validate_graph(_graph(nodes, []))


def test_validate_rejects_duplicate_agent_labels():
    nodes = [
        {"id": "in", "type": "input", "data": {"label": "질문지"}},
        {"id": "a1", "type": "agent", "data": {"label": "같은이름"}},
        {"id": "a2", "type": "agent", "data": {"label": "같은이름"}},  # 중복!
        {"id": "out", "type": "output", "data": {"label": "결과"}},
    ]
    with pytest.raises(ValueError, match="중복"):
        validate_graph(_graph(nodes, []))


def test_validate_rejects_dangling_edge():
    """노드를 가리키지 않는 끊긴 엣지는 친절한 ValueError로 막힌다(raw KeyError 방지)."""
    nodes = [
        {"id": "in", "type": "input", "data": {"label": "질문지"}},
        {"id": "out", "type": "output", "data": {"label": "결과"}},
    ]
    edges = [{"source": "in", "target": "없는노드"}]  # target이 존재하지 않음
    with pytest.raises(ValueError, match="존재하지 않는"):
        validate_graph(_graph(nodes, edges))


def test_validate_passes_valid_graph():
    nodes = [
        {"id": "in", "type": "input", "data": {"label": "질문지"}},
        {"id": "a1", "type": "agent", "data": {"label": "에이전트1", "model": "anthropic:claude-haiku-4-5"}},
        {"id": "out", "type": "output", "data": {"label": "결과"}},
    ]
    validate_graph(_graph(nodes, []))  # 예외 없이 통과하면 OK


def test_validate_rejects_agent_without_model():
    """Agent 노드에 model이 없거나(키 없음) 빈 문자열이면 ValueError로 거부된다(실행 전 KeyError 차단)."""
    for bad_data in ({"label": "에이전트"}, {"label": "에이전트", "model": ""}):
        nodes = [
            {"id": "in", "type": "input", "data": {"label": "질문지"}},
            {"id": "a", "type": "agent", "data": bad_data},
            {"id": "out", "type": "output", "data": {"label": "결과"}},
        ]
        with pytest.raises(ValueError, match="model"):
            validate_graph(_graph(nodes, []))


# --- topo_sort --------------------------------------------------------------

def test_topo_sort_orders_by_edges():
    nodes = [
        {"id": "out", "type": "output", "data": {}},
        {"id": "in", "type": "input", "data": {}},
        {"id": "ag", "type": "agent", "data": {}},
    ]
    edges = [{"source": "in", "target": "ag"}, {"source": "ag", "target": "out"}]
    order = [n["id"] for n in topo_sort(nodes, edges)]
    assert order.index("in") < order.index("ag") < order.index("out")


def test_topo_sort_detects_cycle():
    nodes = [{"id": "a", "type": "agent", "data": {}}, {"id": "b", "type": "agent", "data": {}}]
    edges = [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}]  # 서로 물림
    with pytest.raises(ValueError, match="사이클"):
        topo_sort(nodes, edges)


# --- gather_upstream_outputs ------------------------------------------------

def test_gather_collects_only_agent_outputs_by_label():
    nodes = [
        {"id": "in", "type": "input", "data": {"label": "질문지"}},
        {"id": "a1", "type": "agent", "data": {"label": "에이전트1"}},
        {"id": "out", "type": "output", "data": {"label": "결과"}},
    ]
    nodes_by_id = {n["id"]: n for n in nodes}
    edges = [{"source": "in", "target": "a1"}, {"source": "a1", "target": "out"}]
    outputs = {"in": None, "a1": {"missing_info": "x"}}  # Input 출력은 None

    # out 노드의 상류: Input(None) 제외, Agent(a1)만 label 키로 수집.
    up = gather_upstream_outputs(nodes_by_id["out"], edges, outputs, nodes_by_id)
    assert up == {"에이전트1": {"missing_info": "x"}}

    # a1 노드의 상류: Input뿐이라 비어 있음(질문지는 deps로 따로 주입되므로).
    up_a1 = gather_upstream_outputs(nodes_by_id["a1"], edges, outputs, nodes_by_id)
    assert up_a1 == {}


def test_gather_keeps_str_outputs():
    """스키마 없는 Agent의 텍스트(str) 출력도 상류로 전달된다(dict만 받던 버그 회귀 방지)."""
    nodes = [
        {"id": "a1", "type": "agent", "data": {"label": "텍스트에이전트"}},
        {"id": "out", "type": "output", "data": {"label": "결과"}},
    ]
    nodes_by_id = {n["id"]: n for n in nodes}
    edges = [{"source": "a1", "target": "out"}]
    outputs = {"a1": "순수 텍스트 결과"}  # str 출력

    up = gather_upstream_outputs(nodes_by_id["out"], edges, outputs, nodes_by_id)
    assert up == {"텍스트에이전트": "순수 텍스트 결과"}  # 버려지지 않고 그대로 전달


# --- build_deps -------------------------------------------------------------

def test_build_deps_reads_input_text():
    """inputs["input"](자유 텍스트)가 deps.input_text로 들어간다(단순화 v3)."""
    deps = build_deps({"input": "사고 일시는 작년쯤"})
    assert deps.input_text == "사고 일시는 작년쯤"
    assert deps.upstream == {}


def test_build_deps_tolerates_missing_or_nonstring():
    """input 키가 없거나 문자열이 아니면 빈 문자열로 안전 처리(크래시 방지)."""
    assert build_deps({}).input_text == ""               # 키 없음 → ""
    assert build_deps({"input": 123}).input_text == ""   # 비문자열 → ""
