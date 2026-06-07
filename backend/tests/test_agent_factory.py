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


def test_build_agent_attaches_tools():
    """data.tools에 적힌 도구가 Agent에 실제로 '등록'된다 — 모르는 id는 빠진다(Phase 6).

    출력 타입(str)만 보면 도구를 안 붙여도 통과하므로(TestModel 특성) 검증이 못 된다 →
    실행 후 모델이 실제로 받은 '등록된 도구 목록'을 직접 확인한다(코드리뷰 #3).
    """
    data = {**DATA, "tools": ["download_file", "register_followup", "없는도구"]}
    model = TestModel()
    agent = build_agent(data)
    with agent.override(model=model):
        agent.run_sync("도구를 써라", deps=DEPS)
    names = {t.name for t in model.last_model_request_parameters.function_tools}
    assert names == {"download_file", "register_followup"}  # '없는도구'는 등록에서 빠짐


def test_build_agent_tools_defensive():
    """손상된 tools 값에도 build_agent가 죽지 않는다 — None·문자열은 무시, 중복은 1번만(코드리뷰 #1·#2).

    프런트는 항상 올바른 배열을 쓰지만, API 직접 저장·손수 편집·옛 그래프가 들어올 수 있다.
    """
    # None(JSON null)·문자열 → '도구 없음'으로 안전 처리(예전엔 None이 TypeError로 죽었다).
    for bad in (None, "download_file"):
        model = TestModel()
        agent = build_agent({**DATA, "tools": bad})
        with agent.override(model=model):
            agent.run_sync("x", deps=DEPS)
        assert not model.last_model_request_parameters.function_tools

    # 중복 id → 한 번만 등록(예전엔 pydantic-ai가 UserError로 거부했다).
    model = TestModel()
    agent = build_agent({**DATA, "tools": ["download_file", "download_file"]})
    with agent.override(model=model):
        agent.run_sync("x", deps=DEPS)
    names = [t.name for t in model.last_model_request_parameters.function_tools]
    assert names == ["download_file"]
