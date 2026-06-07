"""Agent 실행 결과 → 요약지표(토큰·비용·시간·재시도) 추출. 순수 함수, DB 없음.

설계 근거: Architecture.md §5(요약지표)·§7. executor가 노드 종료 시 호출한다.
DB 기록(runlog.py)과 분리해 둔다 — "DB를 모르는" executor 경로가 DB 모듈을 거치지 않게.
"""

from genai_prices import calc_price
from pydantic_ai.messages import ModelRequest, RetryPromptPart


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
