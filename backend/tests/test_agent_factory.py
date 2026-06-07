"""A2 단위 확인 — build_agent가 만든 Agent가 순수 텍스트(str)를 내는지(단순화 v3).

API 키 없이 검증한다(agent.override로 실제 모델 대신 TestModel을 끼움).
출력은 항상 텍스트 — 출력 스키마/검증/재시도는 제거됨(Simplification-Proposal.md).
"""

from pydantic_ai.models.test import TestModel

from app.agent_factory import NodeDeps, build_agent

# 손으로 쓴 node.data 1개 (재질문 생성 역할). model은 override되므로 키 호출 없음.
DATA = {
    "model": "openai-chat:gpt-4o-mini",
    "systemPrompt": "부족한 답변에 대해 빈틈을 메울 재질문 목록을 생성하라.",
}

DEPS = NodeDeps(input_text="사고 일시는 작년쯤이고, 상대방은 잘 모르겠어요.")  # 얇은(불충분한) 입력


def test_build_agent_returns_text():
    """모든 Agent 출력은 순수 텍스트(str)다 — 스키마·검증 없이 동작한다."""
    agent = build_agent(DATA)
    with agent.override(model=TestModel()):
        result = agent.run_sync("재질문을 생성하라", deps=DEPS)
    assert isinstance(result.output, str)
