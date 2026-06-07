"""A3 눈으로 확인용 러너 — `python -m app.run_cli`.

하드코딩 그래프(Input → Agent(재질문 생성) → Output)를 end-to-end로 실행하고,
노드 상태(running→done)와 최종 재질문 결과를 콘솔에 찍는다(§7·§12 검증).

API 키(OPENAI_API_KEY)가 있으면 실제 모델로, 없으면 TestModel로 폴백해 키 없이도 돈다.
이 파일은 DB를 쓰지 않는다 — emit이 콘솔 print라 executor의 seam 순수성을 그대로 보여준다.
"""

import asyncio
import itertools
import json
import os
import sys

from dotenv import load_dotenv
from pydantic_ai.models.test import TestModel

from app.executor import execute
from app.sample_graph import SAMPLE_GRAPH, SAMPLE_INPUTS  # 그래프 모양은 한곳(sample_graph)에서 관리


def make_console_emit():
    """콘솔에 `[seq] node_id event {data}` 를 찍는 emit (DB 대신 눈으로 확인용)."""
    seq = itertools.count()

    async def emit(node_id: str, event: str, data: dict) -> None:
        print(f"[{next(seq):>2}] {node_id:<4} {event:<12} {json.dumps(data, ensure_ascii=False)}")

    return emit


async def main() -> None:
    load_dotenv()
    # `python -m app.run_cli test` → 키와 무관하게 TestModel(더미)로 강제(키 없이 데모용).
    # 인자 없이 실행하면: 키가 있으면 실제 모델, 없으면 TestModel로 폴백.
    use_real = "test" not in sys.argv and bool(os.getenv("OPENAI_API_KEY"))
    model_override = None if use_real else TestModel()
    print(f"--- 실행 시작 (모델: {'실제 openai' if use_real else 'TestModel(더미)'}) ---")

    final_result = await execute(
        SAMPLE_GRAPH,
        SAMPLE_INPUTS,
        make_console_emit(),
        model_override=model_override,
    )

    print("\n--- 최종 결과(final_result) ---")
    print(json.dumps(final_result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
