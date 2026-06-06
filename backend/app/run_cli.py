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

# 하드코딩 그래프: 가장 작은 end-to-end (Input → Agent → Output).
# 테스트(tests/test_executor.py)도 이 한 벌을 import해 쓴다 — 그래프 모양을 한곳에서 관리.
SAMPLE_GRAPH = {
    "nodes": [
        {
            "id": "in",
            "type": "input",
            "data": {
                "label": "질문지",
                "inputSchema": [
                    {"id": "q1", "label": "사고 일시는 언제입니까?", "type": "paragraph", "required": True},
                ],
                "sampleInputs": {"q1": "작년쯤"},  # 우 패널 샘플 입력(실행 입력에 덮어써질 수 있음)
            },
        },
        {
            "id": "ag",
            "type": "agent",
            "data": {
                "label": "재질문생성",
                "model": "openai-chat:gpt-4o-mini",
                "systemPrompt": "부족한 답변에 대해 빈틈을 메울 재질문 목록을 생성하라.",
                "retries": 2,
                "outputSchema": {
                    "type": "object",
                    "properties": {
                        "missing_info": {"type": "string"},
                        "followup_questions": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["missing_info", "followup_questions"],
                },
            },
        },
        {"id": "out", "type": "output", "data": {"label": "결과"}},
    ],
    "edges": [
        {"id": "e1", "source": "in", "target": "ag"},
        {"id": "e2", "source": "ag", "target": "out"},
    ],
}

# 실행 시 입력(얇은=불충분한 값). 우 패널 샘플 입력을 덮어쓴다(§4).
SAMPLE_INPUTS = {"q1": "작년쯤"}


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
