# agent-system

LLM 에이전트 파이프라인 빌더 — Input → Agent → Output 그래프를 시각적으로 구성해
"재질문(빈 답변에 대한 후속 질문)"을 생성합니다. 백엔드 FastAPI + Pydantic AI,
프론트 React Flow.

## 실행 방법

### 백엔드 (`backend/`에서)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env          # 그런 다음 키를 채움
uvicorn app.main:app --reload
# http://localhost:8000/docs
```

### 프론트엔드 (`frontend/`에서)

```bash
pnpm install
pnpm dev
# http://localhost:5173
```

## 참고 문서 (부록 A)

원칙: 코드 작성 전 공식문서 확인 — 추측 금지.

- Pydantic AI — https://ai.pydantic.dev/
- pydantic-graph (지금은 미사용) — https://ai.pydantic.dev/graph/
- React Flow v12 — https://reactflow.dev/
- FastAPI SSE — `StreamingResponse(media_type="text/event-stream")` / `sse-starlette`
- SQLModel — https://sqlmodel.tiangolo.com/
- jsonschema — https://python-jsonschema.readthedocs.io/
