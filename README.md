# agent-system

A web-based node editor and agent workflow execution/monitoring system that allows users to visually design, execute, and monitor workflows by assembling and connecting AI agents like components via drag-and-drop.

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

- Pydantic AI — https://ai.pydantic.dev/
- React Flow v12 — https://reactflow.dev/
