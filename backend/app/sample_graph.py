"""공용 샘플 그래프 — 데모 러너(run_cli)와 테스트가 함께 쓰는 한 벌.

그래프 모양을 여기 한곳에서만 정의해 중복을 없앤다.
- `app.run_cli` : 눈으로 확인용 실행기(`python -m app.run_cli`)가 이 그래프를 돌린다.
- `tests/*`     : executor·파이프라인·runs API 테스트가 이 그래프를 import해 쓴다.

테스트도 앱(app)을 import할 뿐, 앱이 테스트를 import하지 않도록 app/ 안에 둔다.
"""

# 하드코딩 그래프: 가장 작은 end-to-end (Input → Agent → Output).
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
