"""extract_tool_calls 단위 검증 — LLM 없이 손으로 만든 메시지로 추출 로직만 본다(§4).

호출(ToolCallPart)은 ModelResponse에, 반환(ToolReturnPart)은 ModelRequest에 들어 있고
tool_call_id로 짝지어진다. _R 스텁은 extract_tool_calls가 쓰는 .all_messages()만 흉내 낸다.
"""

from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
)

from app.metrics import extract_tool_calls


class _R:
    """result 흉내 — extract_tool_calls는 .all_messages()만 호출한다."""

    def __init__(self, messages):
        self._messages = messages

    def all_messages(self):
        return self._messages


def test_extract_matches_call_and_return_by_id():
    """호출+반환이 tool_call_id로 짝지어져 {name, args(dict), result(str)} 1건이 된다."""
    msgs = [
        ModelResponse(parts=[ToolCallPart(tool_name="download_file", args='{"url": "http://x"}', tool_call_id="c1")]),
        ModelRequest(parts=[ToolReturnPart(tool_name="download_file", content="ok-done", tool_call_id="c1")]),
    ]
    assert extract_tool_calls(_R(msgs)) == [
        {"name": "download_file", "args": {"url": "http://x"}, "result": "ok-done"},
    ]


def test_extract_args_dict_passthrough():
    """인자가 이미 dict면 그대로 dict로 나온다(JSON 문자열·dict 둘 다 args_as_dict가 정규화)."""
    msgs = [ModelResponse(parts=[ToolCallPart(tool_name="x", args={"a": 1}, tool_call_id="c2")])]
    assert extract_tool_calls(_R(msgs)) == [{"name": "x", "args": {"a": 1}, "result": None}]


def test_extract_multistep_preserves_order():
    """ModelResponse가 여러 개(멀티스텝)여도 호출 순서대로 이어진다."""
    msgs = [
        ModelResponse(parts=[ToolCallPart(tool_name="first", args=None, tool_call_id="c1")]),
        ModelRequest(parts=[ToolReturnPart(tool_name="first", content="r1", tool_call_id="c1")]),
        ModelResponse(parts=[ToolCallPart(tool_name="second", args=None, tool_call_id="c2")]),
        ModelRequest(parts=[ToolReturnPart(tool_name="second", content="r2", tool_call_id="c2")]),
    ]
    names = [c["name"] for c in extract_tool_calls(_R(msgs))]
    assert names == ["first", "second"]


def test_extract_unmatched_return_is_none():
    """반환이 없는 호출(드묾: 중간 실패 등)은 result=None, args 빈 값은 {}."""
    msgs = [ModelResponse(parts=[ToolCallPart(tool_name="x", args=None, tool_call_id="c9")])]
    assert extract_tool_calls(_R(msgs)) == [{"name": "x", "args": {}, "result": None}]


def test_extract_non_string_content_becomes_json():
    """반환이 문자열이 아니어도(dict 등) model_response_str가 JSON 문자열로 만든다."""
    msgs = [
        ModelResponse(parts=[ToolCallPart(tool_name="x", args=None, tool_call_id="c3")]),
        ModelRequest(parts=[ToolReturnPart(tool_name="x", content={"k": "v"}, tool_call_id="c3")]),
    ]
    (call,) = extract_tool_calls(_R(msgs))
    assert isinstance(call["result"], str)
    assert "v" in call["result"]


def test_extract_no_tools_is_empty():
    """도구 호출이 없으면 빈 리스트(executor가 이때 done에 tool_calls 키를 안 싣는다)."""
    msgs = [ModelResponse(parts=[])]
    assert extract_tool_calls(_R(msgs)) == []
