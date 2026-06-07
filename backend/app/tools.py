"""에이전트가 호출할 수 있는 '도구(tool)' 모음 — 데모용 깡통 구현.

설계 근거: Architecture.md §4·Phase 6 (data.tools + TOOL_REGISTRY).
개발자가 여기에 도구를 구현하고, 비개발자는 프런트에서 토글로 켠다.
공식 문서(Pydantic AI tools): RunContext가 필요 없는 plain tool은
타입힌트 + docstring이 있는 평범한 함수면 된다 — docstring의 인자 설명이
LLM에게 보여줄 도구 설명(JSON 스키마)이 된다.
"""

import asyncio
from collections.abc import Callable

# 데모용 지연: 실제 도구처럼 '일하는 척' 잠깐 멈춘다. asyncio.sleep은 이벤트 루프를 막지
# 않아(동시에 도는 다른 실행·요청을 안 얼린다) time.sleep 대신 쓴다 → 그래서 도구도 async.
# 숫자만 바꾸면 지연이 바뀐다. 테스트는 conftest.py가 이 값을 0으로 만들어 빠르게 돈다.
DEMO_DELAY_SECONDS = 2.0


async def download_file(url: str) -> str:
    """파일을 다운로드한다. (데모용 — 항상 성공, 실제처럼 잠시 걸림)

    Args:
        url: 다운로드할 파일의 주소(URL) 또는 파일 이름.
    """
    await asyncio.sleep(DEMO_DELAY_SECONDS)
    return f"✅ 파일 다운로드 완료(데모): {url}"


async def register_followup(question: str) -> str:
    """재질문(추가로 물어볼 질문)을 등록한다. (데모용 — 항상 성공, 실제처럼 잠시 걸림)

    Args:
        question: 등록할 재질문 내용.
    """
    await asyncio.sleep(DEMO_DELAY_SECONDS)
    return f"✅ 재질문 등록 완료(데모): {question}"


# 도구 id → 함수. build_agent가 node.data["tools"]의 id로 여기서 함수를 찾는다.
# ⚠ 여기 key(id)는 프런트 constants.ts TOOL_OPTIONS의 id와 정확히 일치해야 한다
#   (MODEL_OPTIONS와 같은 양면 계약 — 한쪽만 바꾸면 그 도구가 조용히 안 붙는다).
TOOL_REGISTRY: dict[str, Callable] = {
    "download_file": download_file,
    "register_followup": register_followup,
}
