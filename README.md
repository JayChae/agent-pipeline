# agent-system

> **AI 에이전트를 드래그&드롭으로 조립하고, 그래프로 잇고, 실행을 실시간으로 지켜보는 비주얼 워크플로 도구.**

화면에서 AI 에이전트를 끌어다 놓고(드래그&드롭) 선으로 이어 그래프를 만든 뒤, 실행 버튼을 누르면 각 노드가 **"실행 중 → 완료"로 살아 움직이는 것**을 지켜봅니다. 코드를 한 줄도 쓰지 않고 여러 LLM 에이전트를 엮어 하나의 파이프라인으로 돌릴 수 있습니다.

## 📐 설계 문서

- [전체](_architecture/index.md) — 개요·한눈에 보기·핵심 설계 원칙·양면 계약·용어집
- [백엔드](_architecture/backend.md) — 실행 엔진·그래프 검증·데이터 모델·API·폴링
- [프론트엔드](_architecture/frontend.md) — 에디터·노드/패널·데이터 레이어·런 모니터

## 📁 프로젝트 구조

```
agent-system/
├── backend/                  # FastAPI + Pydantic AI + SQLModel/SQLite
│   └── app/
│       ├── executor.py           # 실행 엔진 (그래프를 노드별로 실행)
│       ├── graph.py              # 순수 함수 (검증·위상정렬·집계)
│       ├── agent_factory.py      # 노드 설정 → pydantic-ai Agent
│       ├── runs.py               # /api/runs (실행·폴링·취소)
│       ├── pipelines.py          # /api/pipelines (그래프 CRUD)
│       └── models.py             # DB 테이블 3개 (Pipeline·Run·LogEvent)
├── frontend/                 # React 19 + React Flow v12 + Vite + Tailwind v4
│   └── src/
│       ├── pages/                # 화면 5종 (목록·에디터·런 로그·런 상세)
│       ├── editor/               # 캔버스·노드·팔레트·속성 패널
│       ├── run/                  # 런 모니터 렌더
│       └── lib/                  # api·라우트 데이터·폴링·상수
└── _architecture/            # 설계 문서 (지금 코드의 실제 모습)
```

## 🚀 실행 방법

### 백엔드 (`backend/`에서)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"        # ".[dev]"는 테스트 도구(pytest·httpx)까지 설치
cp .env.example .env           # 그런 다음 ANTHROPIC_API_KEY / OPENAI_API_KEY 채움
uvicorn app.main:app --reload  # http://localhost:8000/docs

pytest                         # 전체 테스트 (API 키 불필요)
python -m app.run_cli test     # 키 없이 end-to-end 데모 (콘솔로 실행 과정 출력)
```

### 프론트엔드 (`frontend/`에서)

```bash
pnpm install
pnpm dev                       # http://localhost:5173
pnpm build                     # 타입 검사 포함 빌드 (tsc -b && vite build)
```
