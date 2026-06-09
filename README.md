# agent-system

A web-based node editor and agent workflow execution/monitoring system that allows users to visually design, execute, and monitor workflows by assembling and connecting AI agents like components via drag-and-drop.

## 설계 문서

이 프로젝트의 설계도는 [`_architecture/`](_architecture/) 폴더에 있습니다 (지금 코드가 실제로 어떻게 생겼는지를 설명).

- [전체](_architecture/index.md) — 개요·한눈에 보기·핵심 설계 원칙·양면 계약·용어집
- [백엔드](_architecture/backend.md) — 실행 엔진·그래프 검증·데이터 모델·API·폴링
- [프론트엔드](_architecture/frontend.md) — 에디터·노드/패널·데이터 레이어·런 모니터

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
