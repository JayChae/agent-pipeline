"""A2 단위 확인 — build_agent가 만든 Agent가 재질문 dict를 내고 검증·재시도가 도는지.

API 키 없이 검증한다(`agent.override`로 실제 모델 대신 테스트 모델을 끼움):
- 정상 경로: TestModel — 스키마에 맞는 정상 더미를 자동 생성 → validator 통과.
- 재시도 경로: FunctionModel — 1차엔 일부러 틀린 출력 → ModelRetry 발동 → 2차 정상.
"""

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from app.agent_factory import NodeDeps, build_agent

# 손으로 쓴 node.data 1개 (재질문 생성 역할). model은 override되므로 키 호출 없음.
SCHEMA = {
    "type": "object",
    "properties": {
        "missing_info": {"type": "string"},
        "followup_questions": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["missing_info", "followup_questions"],
}

DATA = {
    "model": "anthropic:claude-haiku-4-5",
    "systemPrompt": "부족한 답변에 대해 빈틈을 메울 재질문 목록을 생성하라.",
    "outputSchema": SCHEMA,
    "retries": 2,
}

DEPS = NodeDeps(
    questionnaire=[{"id": "q1", "question": "사고 일시는 언제입니까?"}],
    answers={"q1": "작년쯤"},          # 얇은(불충분한) 답변
)


def test_happy_path_testmodel():
    """정상: 키가 채워진 재질문 dict가 나오고 output_validator를 통과한다."""
    agent = build_agent(DATA)
    with agent.override(model=TestModel()):
        result = agent.run_sync("재질문을 생성하라", deps=DEPS)

    out = result.output
    assert isinstance(out, dict)
    assert {"missing_info", "followup_questions"} <= out.keys()  # 키 채워짐
    assert isinstance(out["followup_questions"], list)           # 스키마대로 list


def test_retry_path_functionmodel():
    """재시도: 틀린 출력(FunctionModel)이면 ModelRetry가 발동해 다시 호출된다."""
    calls = {"n": 0}

    async def wrong_then_right(messages, info: AgentInfo) -> ModelResponse:
        calls["n"] += 1
        tool_name = info.output_tools[0].name            # 출력 툴 이름을 정확히 얻음
        if calls["n"] == 1:
            args = {"missing_info": 123}                  # 타입 틀림 + 필수키 누락 → 검증 실패
        else:
            args = {                                      # 2차: 정상 출력
                "missing_info": "사고 일시가 '작년쯤'으로 불명확함",
                "followup_questions": ["정확한 사고 날짜와 시각은 언제입니까?"],
            }
        return ModelResponse(parts=[ToolCallPart(tool_name=tool_name, args=args)])

    agent = build_agent(DATA)
    with agent.override(model=FunctionModel(wrong_then_right)):
        result = agent.run_sync("재질문을 생성하라", deps=DEPS)

    assert calls["n"] >= 2                                # 재호출됨 = ModelRetry 발동
    assert result.output["missing_info"] == "사고 일시가 '작년쯤'으로 불명확함"


def test_bad_schema_raises_clear_error():
    """잘못된 스키마(최상위 type≠object)는 빌드 시점에 명확한 ValueError로 막힌다."""
    bad = {**DATA, "outputSchema": {"properties": {"x": {"type": "string"}}}}
    with pytest.raises(ValueError, match="type"):
        build_agent(bad)


def test_empty_schema_falls_back_to_text():
    """빈 outputSchema({})는 '스키마 없음' = 순수 텍스트(str) 출력으로 처리(§4)."""
    data = {**DATA, "outputSchema": {}}
    agent = build_agent(data)
    with agent.override(model=TestModel()):
        result = agent.run_sync("자유 텍스트", deps=DEPS)
    assert isinstance(result.output, str)                 # dict가 아니라 텍스트


def test_questionnaire_accepts_ui_panel_keys():
    """deps 계약({id,question})과 UI 패널 표기({questionId,questionText}) 둘 다 허용."""
    deps = NodeDeps(
        questionnaire=[{"questionId": "q1", "questionText": "사고 일시는?"}],  # UI 패널 표기
        answers={"q1": "작년쯤"},
    )
    agent = build_agent(DATA)
    with agent.override(model=TestModel()):
        result = agent.run_sync("재질문", deps=deps)       # KeyError 없이 실행되면 통과
    assert {"missing_info", "followup_questions"} <= result.output.keys()
