# agent-system 개발 TODO

> 이 문서는 [Architecture.md](./Architecture.md) 설계를 **개발 순서대로 펼친 체크리스트**입니다.
> 위에서 아래로 한 항목씩 끝내고 `- [ ]` → `- [x]`로 체크하며 진행하세요.
> 각 항목은 **할 일 / 방법 / 검증** 3줄입니다. **검증을 통과해야 다음 항목**으로 넘어갑니다.

---

## 0. 시작 전 — 대원칙 (3줄만 기억)

1. **공식문서 확인 후 개발.** 기억·추측 금지. Pydantic AI·React Flow·FastAPI·SQLModel은 버전마다 API가 다릅니다 → 부록 A 링크로 시그니처를 확인하고 작성. (Architecture.md §0, 부록 A)
2. **백엔드 먼저(수직 슬라이스).** UI를 한 줄도 짓기 전에 "재질문이 잘 나오는가?"부터 검증합니다. (§10 A → B)
3. **미니멀.** 요청된 것만, 최소 코드로. 노드 타입은 범용 Agent 1종, 역할은 프롬프트+출력 스키마로만 구분.

---

## 진행 현황 한눈에

| 단계 | 내용 | 상태 |
| --- | --- | --- |
| **0** | 개발 환경 & 운영 안전핀 | ✅ |
| **A. 백엔드 수직 슬라이스** | A1 뼈대 → A2 agent_factory → A3 Executor → A4 API+폴링 | ✅ |
| **B. 에디터 얹기** | B5 3열 → B6 저장/로드 → B7 폴링연결 → B8 통합검증(=MVP 완료) | ⬜ |
| **로드맵(확정)** | Phase 1 목록/체이닝 → 2 Logs → 3 플레이그라운드 → 4 견고성 | ⬜ |
| **도입 미정** | SSE 타이핑 · Phase 5 Tool노드 · Phase 6 병렬/durable | 🟡 보류 |

---

## 0단계. 개발 환경 & 운영 안전핀 (코딩 첫 줄 전)

- [x] **0-1 프로젝트 폴더 + 의존성** — *Architecture.md §3, §9*
  - **할 일**: `backend/`·`frontend/` 폴더를 §3 구조대로 만들고 §9 버전 핀으로 의존성 설치, `.env` 준비.
  - **방법**: 백엔드 `pyproject.toml`(fastapi, uvicorn, pydantic-ai-slim[openai,anthropic], sqlmodel, python-dotenv, jsonschema). 프론트 `pnpm create vite@latest`(React+TS) 후 @xyflow/react·axios·react-router-dom·tailwindcss v4(@tailwindcss/vite). `.env.example` → `.env`에 `ANTHROPIC_API_KEY`·`OPENAI_API_KEY`.
  - **검증**: `uvicorn app.main:app --reload`로 `/docs` 열림 / `pnpm dev`로 화면 뜸 / `.env` 로드됨.

- [x] **0-2 공식문서 확인 습관** — *부록 A*
  - **할 일**: 부록 A 문서 6개를 북마크하고, 각 항목 구현 직전 관련 문서를 먼저 본다.
  - **방법**: Pydantic AI(`StructuredDict`/`output_validator`/deps) · React Flow v12(`updateNodeData`/`toObject`) · FastAPI · SQLModel(JSON 컬럼) · jsonschema.
  - **검증**: (습관) 새 API를 쓸 때마다 추측 대신 문서 1개 이상 확인.

> 🔧 **운영 안전핀** — 아래 단계에서 **함께** 구현합니다(별도 작업 아님):
> CORS(→A1) · WAL+busy_timeout(→A1) · 고아 task 리퍼(→A1) · per-request 타임아웃+cancel(→A4).
> **관측성**: 1차 수단은 자체 LogsPage(노드 상태/출력 + 토큰·비용·시간·재시도 요약지표, →Phase 2). 더 깊은 트레이스가 필요할 때만 선택적으로 Pydantic AI Logfire/OTel을 켜고, 실제 PII가 흐르면 `include_content=False` 또는 self-host(§11).
> **Alembic 마이그레이션**은 §5 스키마가 바뀔 때만. **법률 PII 거버넌스**는 MVP 범위 밖(의식적 제외, §11).

---

## Phase A — 백엔드 수직 슬라이스 (UI 없이 가치 검증)

- [x] **A1. 백엔드 뼈대 + DB** — *§5, §11* ✅ **완료**
  - **할 일**: FastAPI 앱 + SQLModel 3테이블(Pipeline/Run/LogEvent) + SQLite `dev.db` 시작 시 자동 생성 + WAL/busy_timeout + .env 로드 + CORS + 고아 리퍼.
  - **방법**: `models.py`(§5 그대로, JSON 컬럼 = `Field(sa_column=Column(JSON))`) / `db.py`(엔진 + `create_all` + `PRAGMA journal_mode=WAL`·`busy_timeout`) / `main.py`(앱 + `CORSMiddleware`로 `:5173` 허용 + startup에서 오래된 `running` Run을 `error`로 마감하는 리퍼).
  - **검증**: 서버 기동 시 `dev.db`와 3테이블 생성(`/docs`에서 확인) + WAL 파일(`dev.db-wal`) 생김 + `PRAGMA busy_timeout` 조회값 ≠ 0 + 일부러 `running`으로 남긴 묵은 Run이 재기동 시 `error`로 마감됨(리퍼). (CORS는 B7 폴링이 차단 없이 동작으로 확인.) → **4기준 전부 통과.**
  - **구현 중 보강(코드리뷰 반영)**: ① datetime은 **naive UTC**(`utc_now()`)로 통일 — SQLite가 tz 못 지켜 비교 시 `TypeError` 방지(§5). ② **`PRAGMA foreign_keys=ON`** 추가 — FK 선언이 실제 강제되게(§5·§7). ③ WAL은 `init_db` 1회, busy_timeout·FK는 connect 리스너로(연결마다). ④ 리퍼는 `anyio.to_thread`로 오프로드. ⑤ DB 경로 절대경로 고정. ⑥ CORS 출처 `.env`의 `FRONTEND_ORIGIN`으로 설정 가능(§11).

- [x] **A2. agent_factory 단위 확인** — *§4, §7, §12* ✅ **완료** ← **가장 먼저 오는 가치 검증**
  - **할 일**: 손으로 쓴 `node.data` dict 1개 → `build_agent` → `run_sync`로 재질문 dict(`{missing_info, followup_questions}`)가 나오고 output_validator를 통과하는지 확인.
  - **방법**: `agent_factory.py`에 `build_agent(node.data)` — 모델 문자열 핀(`anthropic:...` / `openai-chat:...`, bare `openai:` 금지), 출력 스키마 JSON → `StructuredDict(schema)`, **같은 스키마**로 `@agent.output_validator`(`jsonschema.validate`, 실패 시 `ModelRetry`), `NodeDeps` + `@agent.system_prompt`로 deps 주입(§7 코드). API 키 없으면 `TestModel`로, **재시도 경로는** 일부러 틀린 출력을 내는 `FunctionModel`로 검증.
  - **검증**: 정상 → 키 채워진 재질문 dict + 검증 통과 / 틀린 출력(FunctionModel) → `ModelRetry` 재시도 발동.

- [x] **A3. Executor v1 (end-to-end, UI 없이)** — *§7, §5* ✅ **완료**
  - **할 일**: 위상정렬 → 범용 Agent 1회 실행(`agent.run()`) → deps로 질문지/답변+상류출력 주입 → 노드 상태(running/done)와 종료 시 요약지표(토큰·비용·시간·재시도)를 LogEvent로 기록. 하드코딩 graph(`Input→Agent→Output`)로 전 구간 실행.
  - **방법**: `graph.py`(`validate_graph`: Input 1·Output 1·빈 그래프 거부·**Agent label 고유** / `topo_sort`: Kahn, 사이클이면 ValueError / `gather_upstream_outputs`) → `executor.py`의 단일 seam `execute(graph, inputs, emit)` + `run_node` 분기 → `runlog.py`(LogEvent 기록 + `seq` 채번). 토큰은 `result.usage()`, attempts는 재시도 횟수, run 합계는 Run에 적재.
  - **검증**: 테스트/CLI로 하드코딩 graph 실행 → `outputs`에 재질문 dict, LogEvent에 running→done 행, `done` data에 `{output, tokens, cost, duration_ms, attempts}`. → **17개 테스트 통과 + `python -m app.run_cli test` end-to-end 확인.**
  - **구현 중 보강(공식문서·코드리뷰·simplify 반영)**: ① `result.usage()` → **`result.usage`(속성)**, 비용=`genai_prices.calc_price`, attempts=`RetryPromptPart`+1(공식 확인). ② executor가 agent를 내부 생성 → 인스턴스 `.override` 불가 → **`execute(..., model_override=)`** 로 TestModel 주입(`agent.run(model=...)`). ③ **`userPrompt`** 노드 필드 추가(없으면 기본 트리거). ④ 버그픽스: 텍스트(str) 출력 소실(`upstream`이 dict만 받던 것 → `dict|str`), 끊긴 엣지 KeyError(`validate_graph`가 엣지 양끝 검증). ⑤ `done` data에 `status:"done"` 동봉(폴링 균일화). ⑥ 지표계산을 **`metrics.py`**(순수함수)로 분리해 execute의 DB-무관 seam 유지. ⑦ event/status를 `models.py` 상수로 중앙화.

- [x] **A4. API + 폴링 (수직 슬라이스 완성)** — *§6, §11* ✅ **완료**
  - **할 일**: `/api/runs/start`가 Run 생성 + executor를 **백그라운드 task**로 시작 + `{run_id}` 즉시 반환. `/api/runs/{id}` 폴링으로 노드별 최신 상태/출력. `/api/runs/{id}/cancel`로 `task.cancel()`. `agent.run`에 per-request 타임아웃.
  - **방법**: `schemas.py`(요청/응답) + `asyncio.create_task`. **task 핸들을 모듈 레벨 `set`에 보관 + `add_done_callback`으로 제거**(GC로 사라짐 방지). 실패 마감: 예외 시 `status=error` + 부분결과(`final_result.partial`) 저장. emit/폴링은 **짧은 DB 세션**, 동기 작업 길면 `run_in_threadpool`.
  - **검증**: `curl`로 start → `run_id` 받고, `/runs/{id}` 폴링 시 running→done, `final_result`에 재질문 목록 저장. 실행 중 `cancel` 호출 → run이 멈추고 `status=error`로 마감 + 타임아웃보다 오래 걸리는 호출 → 타임아웃으로 중단되고 `status=error`. ✅ **여기까지가 수직 슬라이스 — UI 없이 재질문이 DB에 저장되고 폴링으로 읽힘.** → **4개 API 테스트(정상/취소/타임아웃/404) 통과 + 서버 기동 후 라우트·404 스모크 확인.**
  - **구현 중 보강(공식문서·설계 반영)**: ① task 보관을 `set` → **`dict[run_id, Task]`**(GC 방지 + cancel이 run_id로 조회). ② 취소 마감 쓰기를 **`asyncio.shield`**로 보호(같은 취소에 마감까지 끊기지 않게). ③ per-request 타임아웃은 **이중** — pydantic-ai 네이티브 `model_settings={"timeout":N}`(실제 HTTP 호출) + `asyncio.timeout`(재시도·검증 포함 wall-clock 하드 캡, TestModel/FunctionModel로 검증 가능). ④ `TimeoutError`는 `str()`가 빈 문자열 → runner에서 **친절한 메시지**로 치환. ⑤ 백그라운드는 `asyncio.create_task`(FastAPI `BackgroundTasks`는 "작고 빠른 작업용"이라 부적합 — 공식문서). ⑥ 폴링 GET은 **sync `def`**(FastAPI가 threadpool에서 실행 → 짧은 세션 가이드 충족), start/cancel은 `async def`.

---

> 📌 **프론트 함정 체크리스트 (B 시작 전 필독)** — *§8*
> - 패키지는 `@xyflow/react`(구 `reactflow` 아님). `import '@xyflow/react/dist/style.css'` **필수**(없으면 노드 안 보임).
> - `nodeTypes`는 **모듈 스코프 상수**(컴포넌트 안에서 만들면 무한 리렌더).
> - 훅(`useReactFlow` 등) 쓰는 컴포넌트는 전부 `<ReactFlowProvider>` 안.
> - `node.data` 직접 변경 금지(항상 새 객체). 드롭 위치는 `screenToFlowPosition`.
> - 노드 안 `<input>/<textarea>`엔 `className="nodrag"`(없으면 노드가 끌려감).
> - 폴링 응답마다 전체 `setNodes` 금지 → **변한 노드만** `updateNodeData(nodeId, …)`.

---

## Phase B — 에디터 얹기 (백엔드는 이미 검증됨)

- [ ] **B5. 에디터 3열 레이아웃** — *§3, §4*
  - **할 일**: `<ReactFlowProvider>` 안에 좌 Palette(Input/Agent/Output) + 중 Canvas(Background+Controls) + 우 PropertyPanel(**label**·model·systemPrompt·outputSchema(JSON)·retries·questionId 편집). *label은 fan-in `deps.upstream` 키이자 `validate_graph` 고유성 검증 대상이라 반드시 편집 가능해야 함(§4·§7).*
  - **방법**: `App.tsx`에 react-router-dom 3페이지(PipesPage `/`, EditorPage `/editor/:id?`, LogsPage `/logs`). EditorPage는 얇은 껍데기 → `editor/Editor.tsx`. `nodeTypes.ts`(모듈 스코프) + `nodes/` 3종. Tailwind v4(`@tailwindcss/vite` + `index.css`에 `@import "tailwindcss";`). 드롭은 `screenToFlowPosition`.
  - **검증**: 캔버스에 노드 보임(=CSS OK) + 팔레트 드롭/연결/우패널 편집 동작 + 입력칸에서 드래그 안 끌림(nodrag).

- [ ] **B6. 저장 / 로드 (Pipeline CRUD)** — *§6*
  - **할 일**: **백엔드** `/api/pipelines` CRUD 라우트(GET 목록·POST·GET/{id}·PUT/{id}·DELETE/{id}, §6) 구현 + **프론트**에서 `toObject()`(`{nodes, edges, viewport}`) JSON 저장·복원. *(A4까지는 `/api/runs/*`만 만들었으므로 pipelines 라우트는 여기서 처음 추가)*
  - **방법**: 백엔드는 `main.py`에 라우트 + `schemas.py` 요청/응답 모델. 프론트는 `lib/api.ts`(axios)로 호출. **저장 시 런타임 필드(`status`/`output`) 제외** — 영속 그래프엔 설계만 담는다(§4).
  - **검증**: 파이프라인 저장 후 새로고침 → 그대로 복원(`/api/pipelines/{id}`).

- [ ] **B7. 프론트 폴링 연결** — *§8*
  - **할 일**: 실행 시 `/runs/start` 호출 → `/runs/{id}`를 ~1초 폴링 → **변한 노드만** `updateNodeData`로 running→done 표시.
  - **방법**: `lib/poll.ts`(axios). `status`가 `done`/`error`면 폴링 종료. 전체 `setNodes` 금지.
  - **검증**: 실행하면 노드가 위상정렬 순서대로 running→done으로 바뀜.

- [ ] **B8. 1차 목표 통합 검증** — *§12* ← **MVP 완료 기준**
  - **할 일**: 에디터에서 직접 `Input → Agent(재질문 생성) → Output`을 만들고 얇은 답변 투입 → running→done 관찰 → 빈틈 **재질문 목록** 생성 + 출력 스키마 검증 통과.
  - **방법**: §12 검증 절차 **1~5** 수행. *(로그 재생=step 6은 `/runs/{id}/logs`·LogsPage가 생기는 **Phase 2**에서 확인 — MVP 완료 기준에는 포함하지 않음)*
  - **검증**: end-to-end로 재질문 목록이 화면에 뜨고 `final_result`가 합리적. 🎉 **MVP 완료.**

---

## 이후 로드맵 (확정 — 순서대로)

- [ ] **Phase 1 — 목록/CRUD + 다중 Agent 체이닝 + 갈래 파이프** — *§4, §10*
  - **할 일**: shadcn 사이드바 + Pipes data-table(목록/생성/수정/검색/필터/페이지네이션). 다중 Agent(질문항목별) 체이닝, Output이 전체 재질문 집계. [qna.md](./qna.md) "손해배상 질문지 파이프"(질문별 fan-out → 통합검수 fan-in) 실전 구성.
  - **방법**: shadcn `sidebar`·`data-table` 추가. 각 Agent에 `questionId` 설정으로 "질문별 담당". `validate_graph`는 fan-in 허용(incoming 개수 제한 X).
  - **검증**: 목록 페이지 CRUD 동작 + 갈래 파이프 실행 시 통합검수가 갈래 출력을 모아 최종 재질문 목록 생성. ⚠️ **데모는 N=1~2 갈래로 작게**(MVP는 순차라 N 크면 느림, §11).

- [ ] **Phase 2 — Logs 페이지 + 비용 표** — *§5, §6*
  - **할 일**: LogsPage(폴링 라이브 + `seq` 재생, 동일 렌더러) + run별 비용·소요시간·재시도 표.
  - **방법**: `/api/runs`(이력) + `/api/runs/{id}/logs`(재생). 요약지표(§5)를 표로 노출.
  - **검증**: 과거 run 재생이 라이브와 동일 + run별 토큰/비용/시간이 표에 보임. → 로그·비용 관리를 자체 사이트에서 완결.

- [ ] **Phase 3 — 플레이그라운드 + 폼 스키마 빌더** — *§10, §11*
  - **할 일**: 저장 없이 현재 그래프를 실행(시뮬레이션 플레이그라운드). 비개발자(법무팀)용 **출력 스키마 폼 빌더**(필드명·타입·필수를 클릭으로 추가 → 내부에서 JSON 스키마로 변환).
  - **방법**: `/runs/start`에 임시 graph+answers. 폼 → JSON 스키마 변환(검증·재시도 로직은 그대로).
  - **검증**: 저장 안 하고 실행됨 + 폼으로 만든 스키마가 JSON 스키마로 변환되어 검증 동작. (법무팀이 직접 설계·수정이 핵심 목표 → 실제 온보딩 시점에 우선순위 ↑)

- [ ] **Phase 4 — 견고성** — *§10, §11*
  - **할 일**: error 상태 UI 노출, 노드 retries UI, **노드별 타임아웃·토큰 상한**(폭주/비용 방지), 연결 검증 `isValidConnection`(self-loop 금지). — 모두 폴링 MVP 위에서 SSE 없이 검증 가능. *(`sse-starlette` 끊김 감지/keep-alive는 SSE 배관의 일부 → 아래 "도입 미정 — SSE"로 이동)*
  - **방법**: React Flow `isValidConnection` + 노드 설정에 타임아웃/토큰 상한.
  - **검증**: self-loop 연결 막힘 + 타임아웃 동작. ⚠️ **incoming 1개 강제 금지** — 통합/집계 에이전트는 fan-in(여러 incoming)이 정상(§4).

---

## 도입 미정 (검토 후 결정 — 지금은 안 함) 🟡

> 아래 3개는 **할지 말지 아직 미정**이라 확정 로드맵에서 분리했습니다. 필요성이 확인되면 그때 별도 설계.
> 공통: MVP의 `execute()`·노드·출력 스키마·LogEvent **계약은 그대로 두고** 갈아끼우는 구조라, 지금 미뤄도 나중에 비용이 작습니다.

- 🟡 **(미정) 실시간 타이핑 (SSE)** — *§10, §8*
  - 폴링 → **SSE 토큰 스트리밍**으로 업그레이드해 ChatGPT식 타이핑 효과. `emit`만 큐+`StreamingResponse`로 교체, 프론트 `@microsoft/fetch-event-source` 추가. 큐/sentinel + `sse-starlette` keep-alive/끊김 감지 배관은 **모두 이 단계에서** 별도 설계(확정 Phase 4가 아님).
  - **도입 판단 기준**: "노드별 running/done 표시"로 부족하고 토큰 단위 진행이 꼭 필요해질 때.

- 🟡 **(미정) Phase 5 — Tool 노드 + 인터랙티브 루프** — *§10*
  - Tool(함수) 노드(`Tool.from_schema`) + `agent.iter()`로 툴 호출 가시화. 사람이 직접 답하는 **진짜 인터랙티브 재질문 루프**(pause/resume).
  - **도입 판단 기준**: 에이전트가 외부 함수를 호출해야 하거나, 사람-에이전트 왕복 대화가 필요해질 때.

- 🟡 **(미정) Phase 6 — 진짜 병렬 / durable resume** — *§10*
  - 진짜 병렬 fan-out/fan-in 또는 durable resume → `execute()` **내부만** pydantic-graph로 교체(UI·로그 계약 불변). 검증 결과로 되돌아가는 루프(반복 인터프리터)가 필요해지면 같은 자리에서 교체.
  - **도입 판단 기준**: 갈래가 많아 순차 실행이 너무 느리거나, 중단 후 재개(resume)가 필요해질 때.

---

## 참고 — 프로덕션 자동 실행 (나중)

저장된 파이프라인을 회사 서비스가 **고객 답변마다 자동 실행**하는 운영 경로(큐 + 크론 워커, 버전 스냅샷, 원자적 claim)는 [Architecture.md](./Architecture.md) **§13**에 정의되어 있습니다. 같은 `execute()` seam을 재사용하므로 MVP를 다시 짜지 않습니다 — 입구(누가 enqueue/실행하나)와 저장 필드 몇 개만 추가됩니다.
