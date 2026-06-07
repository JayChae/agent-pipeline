"""Agent 실행 결과 → 요약지표(토큰·비용·시간·재시도) 추출. 순수 함수, DB 없음.

설계 근거: Architecture.md §5(요약지표)·§7. executor가 노드 종료 시 호출한다.
DB 기록(runlog.py)과 분리해 둔다 — "DB를 모르는" executor 경로가 DB 모듈을 거치지 않게.
"""

from genai_prices import calc_price
from pydantic_ai.messages import (
    BaseToolCallPart,
    BaseToolReturnPart,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
)


def _split_model(model_str: str) -> tuple[str, str]:
    """노드의 model 문자열을 (provider, model_ref)로 분리.

    예: "anthropic:claude-haiku-4-5" → ("anthropic", "claude-haiku-4-5").
    pydantic-ai의 'openai-chat'/'openai-responses' 접두사는 가격표상 provider 'openai'로 매핑.
    """
    provider, _, ref = model_str.partition(":")
    provider = {"openai-chat": "openai", "openai-responses": "openai"}.get(provider, provider)
    return provider, ref


def _count_attempts(result) -> int:
    """모델 재시도 횟수 + 1 = 총 시도 횟수.

    재시도는 메시지 기록에 RetryPromptPart로 남는다(공식 확인) → 그 개수를 센다.
    출력은 텍스트라 보통 1이지만, 도구 재시도 등이 생기면 그대로 집계된다(계약 불변).
    """
    retries = sum(
        1
        for m in result.all_messages()
        if isinstance(m, ModelRequest)
        for p in m.parts
        if isinstance(p, RetryPromptPart)
    )
    return retries + 1


def compute_metrics(result, model_str: str, duration_ms: int) -> dict:
    """Agent 실행 결과에서 종료 요약지표를 뽑는다 → done 이벤트 data(§5).

    반환: {tokens, cost, duration_ms, attempts}.
    """
    usage = result.usage                        # 속성(괄호 없음). total_tokens = input+output.
    provider, ref = _split_model(model_str)
    try:
        cost = float(calc_price(usage, ref, provider_id=provider).total_price)
    except Exception:
        cost = 0.0                              # 모델을 가격표에서 못 찾거나 오프라인 → 안전 폴백
    return {
        "tokens": usage.total_tokens,
        "cost": cost,
        "duration_ms": duration_ms,
        "attempts": _count_attempts(result),
    }


def extract_tool_calls(result) -> list[dict]:
    """실행 기록에서 '어떤 툴이 어떤 인자로 호출돼 무엇을 반환했는지'를 호출 순서대로 뽑는다.

    done 이벤트 data에 실어 실행 화면에 노출한다(§4·§7). _count_attempts와 같은
    all_messages() 순회 패턴 — 순수 함수라 DB를 모른다.

    매칭: 반환은 ModelRequest에, 호출은 ModelResponse에 들어 있고 tool_call_id로 짝지어진다.
    먼저 id→반환문자열 맵을 만든 뒤, 메시지 순서대로 호출을 훑어 순서가 보존된 리스트를 만든다
    (멀티스텝=ModelResponse가 여러 개여도 그대로 이어진다).

    Base* 부모 클래스로 매칭한다 — 평범한 함수 툴(ToolCallPart/ToolReturnPart)뿐 아니라
    네이티브·빌트인 툴(NativeTool*Part) 같은 다른 종류까지 한꺼번에 잡기 위해서(향후 대비).
    RetryPromptPart(도구 재시도)는 BaseToolReturnPart의 서브클래스가 아니라 끌려오지 않는다(확인됨).
    """
    # 1) id → 반환 문자열. model_response_str()은 None=''·dict=JSON으로 항상 str을 돌려준다(예외 없음).
    returns: dict[str, str] = {
        p.tool_call_id: p.model_response_str()
        for m in result.all_messages()
        if isinstance(m, ModelRequest)
        for p in m.parts
        if isinstance(p, BaseToolReturnPart)
    }
    # 2) 호출을 메시지·파트 순서대로 → {name, args, result}. 짝 없는 호출(반환 누락)은 result=None.
    #    args_as_dict()는 JSON 문자열·dict·빈 값·깨진 JSON을 모두 dict로 정규화한다(예외 없음).
    return [
        {"name": p.tool_name, "args": p.args_as_dict(), "result": returns.get(p.tool_call_id)}
        for m in result.all_messages()
        if isinstance(m, ModelResponse)
        for p in m.parts
        if isinstance(p, BaseToolCallPart)
    ]
