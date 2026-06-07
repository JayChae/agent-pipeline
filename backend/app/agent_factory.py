"""노드 설정(node.data dict) 하나를 받아 pydantic-ai Agent 1개로 만드는 공장.

설계 근거: Architecture.md §4(노드)·§7(agent_factory 규칙·NodeDeps 코드).
역할(추출/생성/검토)은 노드 타입이 아니라 **프롬프트**로만 구분한다.
출력은 항상 순수 텍스트(str)다 — 단순화 v3(Simplification-Proposal.md).
"""

from dataclasses import dataclass, field

from pydantic_ai import Agent, RunContext

from app.tools import TOOL_REGISTRY


@dataclass
class NodeDeps:
    """에이전트에 넘기는 데이터(입력 텍스트·상류 출력)를 담는 한 통로.

    "역할은 프롬프트, 데이터는 deps"로 분리한다(§7). 프롬프트 문자열에 데이터를
    박지 않고, 아래 inject_context가 deps를 읽어 사람이 읽기 좋은 블록으로 만든다.
    입력은 자유 텍스트 한 덩어리 — 라벨이 필요하면 사용자가 텍스트 안에 직접 쓴다(단순화 v3).
    """

    input_text: str                 # 시작 입력(자유 텍스트 한 덩어리)
    upstream: dict[str, str] = field(default_factory=dict)  # {nodeLabel: 출력 텍스트}


def build_agent(data: dict) -> Agent:
    """node.data dict 1개 → 설정된 Agent. (모델 + 프롬프트)

    출력은 항상 순수 텍스트(str)다. 구조화 출력(출력 스키마)·입력 필터(fieldId)는
    비개발자 단순화를 위해 제거했다. DB 저장·라우터 분기처럼 구조가 꼭 필요한
    노드는 나중에 그 노드에만 다시 얹는다(Simplification-Proposal.md §3-3).
    """
    model = data["model"]
    # bare 'openai:'는 deprecated(§7) → 명확한 접두사만 허용하고 일찍 막는다.
    if model.startswith("openai:"):
        raise ValueError("'openai:' 대신 'openai-chat:' 또는 'openai-responses:'를 쓰세요")

    # data.tools(도구 id 목록)를 레지스트리의 함수로 바꾼다. 방어적으로:
    #  - 리스트가 아니면(None·문자열 등 손상된/옛 그래프) 도구 없음으로 본다(크래시 방지).
    #  - 중복 id는 한 번만 남긴다(같은 도구 2번 등록은 pydantic-ai가 에러로 거부).
    #  - 모르는 id는 건너뛴다(그래프 단계 검증은 validate_graph가 미리 막는다).
    raw_tools = data.get("tools")
    tool_ids = list(dict.fromkeys(raw_tools)) if isinstance(raw_tools, list) else []
    selected_tools = [TOOL_REGISTRY[t] for t in tool_ids if t in TOOL_REGISTRY]

    agent = Agent(
        model,
        deps_type=NodeDeps,
        output_type=str,                              # 모든 노드 출력 = 순수 텍스트
        system_prompt=data.get("systemPrompt", ""),   # 역할(task) = 정적 프롬프트
        tools=selected_tools,                         # 선택된 도구를 붙인다(공식 문서: tools=[함수들])
        # 모델(프로바이더) 확인을 '실행 시점'으로 미룬다 → 빌드 단계에서 API 키를
        # 요구하지 않아 키 없이 단위 검증(TestModel/override) 가능(§12). 잘못된 모델
        # 문자열은 실제 run 때 명확한 에러로 드러난다.
        defer_model_check=True,
    )

    @agent.system_prompt
    def inject_context(ctx: RunContext[NodeDeps]) -> str:
        """deps(입력 텍스트·상류 출력)를 사람이 읽기 좋은 블록으로 주입(§7)."""
        d = ctx.deps
        lines = ["[입력]", d.input_text or "(미입력)"]
        if d.upstream:                               # 앞 노드 출력(fan-in이면 여러 개, 항상 텍스트)
            lines.append("\n[이전 단계 결과]")
            for label, out in d.upstream.items():
                lines.append(f"- {label}: {out}")
        return "\n".join(lines)

    return agent
