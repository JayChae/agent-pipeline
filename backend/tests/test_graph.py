"""graph.py 단위 검증 — 검증·위상정렬·상류수집·deps정규화가 규칙대로 도는지(§7)."""

import jsonschema
import pytest

from app.graph import (
    _TYPE_TO_JSONSCHEMA,
    _check_type_table,
    build_deps,
    gather_upstream_outputs,
    schema_from_fields,
    topo_sort,
    validate_graph,
    validate_inputs,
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


def test_validate_rejects_unknown_input_type():
    """Input 필드 type이 허용 목록 밖이거나(예: 'file') 누락(None)이면 ValueError로 거부된다(#6/#10)."""
    for bad_field in ({"id": "f", "type": "file"}, {"id": "f"}):  # 미지 타입 / 타입 없음
        nodes = [
            {"id": "in", "type": "input", "data": {"inputSchema": [bad_field]}},
            {"id": "out", "type": "output", "data": {"label": "결과"}},
        ]
        with pytest.raises(ValueError, match="알 수 없는 입력 타입"):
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

def test_build_deps_run_inputs_override_sample():
    input_node = {
        "data": {
            "inputSchema": [{"id": "q1", "label": "사고 일시는?", "type": "paragraph", "required": True}],
            "sampleInputs": {"q1": "샘플답변"},
        }
    }
    deps = build_deps(input_node, {"q1": "실행답변"})
    assert deps.input_schema == [{"id": "q1", "label": "사고 일시는?", "type": "paragraph", "required": True}]
    assert deps.inputs["q1"] == "실행답변"  # 실행 입력이 샘플을 덮어씀(§4)


def test_build_deps_tolerates_null_fields():
    """inputSchema/sampleInputs가 JSON에서 null이어도 기본값으로 안전 처리(크래시 방지)."""
    input_node = {"data": {"inputSchema": None, "sampleInputs": None}}
    deps = build_deps(input_node, {"q1": "실행값"})
    assert deps.input_schema == []          # None → [] 로 안전
    assert deps.inputs == {"q1": "실행값"}   # None → {} 위에 실행 입력만


# --- schema_from_fields / validate_inputs (Phase 1 입력계약) -----------------

def test_schema_from_fields_maps_types_and_required():
    """5종 타입이 JSON Schema로 변환되고, required:true 필드만 required 목록에 들어간다."""
    fields = [
        {"id": "name", "type": "text", "required": True},
        {"id": "memo", "type": "paragraph"},
        {"id": "age", "type": "number"},
        {"id": "ok", "type": "boolean"},
        {"id": "extra", "type": "json"},
    ]
    assert schema_from_fields(fields) == {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "memo": {"type": "string"},
            "age": {"type": "number"},
            "ok": {"type": "boolean"},
            "extra": {},                    # json = 제약 없음(어떤 값이든 허용)
        },
        "required": ["name"],               # required:true인 name만
    }


def test_schema_from_fields_no_required_key_when_none():
    """required 필드가 하나도 없으면 'required' 키 자체를 넣지 않는다."""
    schema = schema_from_fields([{"id": "memo", "type": "paragraph"}])
    assert "required" not in schema


def _input_graph(fields):
    """Input 노드 1개만 있는 최소 그래프(validate_inputs 테스트용)."""
    return {"nodes": [{"id": "in", "type": "input", "data": {"inputSchema": fields}}], "edges": []}


def test_validate_inputs_accepts_matching():
    """양식에 맞는 입력은 통과(None 반환)."""
    graph = _input_graph([{"id": "q1", "type": "paragraph", "required": True}])
    assert validate_inputs(graph, {"q1": "작년쯤"}) is None


def test_validate_inputs_rejects_wrong_type():
    """글(string) 필드에 숫자를 보내면 오류 문자열 반환(→422)."""
    graph = _input_graph([{"id": "q1", "type": "paragraph", "required": True}])
    error = validate_inputs(graph, {"q1": 123})
    assert error is not None and "q1" in error


def test_validate_inputs_rejects_missing_required():
    """required 필드를 안 보내면 오류(보낸 값만 검사 — sampleInputs로 안 채움)."""
    graph = _input_graph([{"id": "q1", "type": "paragraph", "required": True}])
    assert validate_inputs(graph, {}) is not None


def test_validate_inputs_skips_when_not_one_input_node():
    """Input 노드가 1개가 아니면 검증을 건너뛴다(실행 시 validate_graph가 거부)."""
    graph = {"nodes": [], "edges": []}
    assert validate_inputs(graph, {"anything": 1}) is None


def test_schema_from_fields_skips_malformed_entries():
    """필드 항목이 dict가 아니거나 id가 비정상이면 건너뛴다(크래시 없음, #1)."""
    fields = ["oops", {"type": "text"}, {"id": 5, "type": "text"}, {"id": "ok", "type": "text"}]
    assert schema_from_fields(fields) == {"type": "object", "properties": {"ok": {"type": "string"}}}


def test_validate_inputs_skips_malformed_graph():
    """그래프가 구조적으로 망가졌으면 검증을 건너뛴다(None) — 500을 내지 않는다(#1)."""
    assert validate_inputs({}, {"x": 1}) is None                         # nodes 키 없음
    assert validate_inputs({"nodes": "bad"}, {"x": 1}) is None           # nodes가 리스트 아님
    assert validate_inputs({"nodes": [{"id": "n"}]}, {"x": 1}) is None   # 노드에 type 없음→input 못찾음
    assert validate_inputs({"nodes": [{"id": "in", "type": "input", "data": "bad"}]}, {"x": 1}) is None
    assert validate_inputs(
        {"nodes": [{"id": "in", "type": "input", "data": {"inputSchema": "bad"}}]}, {"x": 1}
    ) is None


def test_validate_inputs_truncates_long_value_echo():
    """타입 오류 메시지에 호출자가 보낸 큰 값이 통째로 반향되지 않게 잘린다(#5)."""
    graph = _input_graph([{"id": "n", "type": "number"}])
    error = validate_inputs(graph, {"n": "x" * 500})
    assert error is not None and error.endswith("…") and len(error) < 300


def test_check_type_table_catches_bad_fragment(monkeypatch):
    """타입 표 조각은 import 시 _check_type_table이 검증한다 — 잘못된 조각이 들어가면 SchemaError로
    개발 시점에 즉시 잡힌다. 그래서 validate_inputs는 요청마다 다시 검사하지 않아도 된다(#3)."""
    _check_type_table()                                  # 현재 표는 통과
    monkeypatch.setitem(_TYPE_TO_JSONSCHEMA, "broken", {"type": "not-a-real-type"})
    with pytest.raises(jsonschema.SchemaError):
        _check_type_table()
