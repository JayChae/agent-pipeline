# agent-system 개발 TODO

> 이 문서는 [Architecture.md](./Architecture.md)(v2 — 범용 워크플로우 엔진) 설계를 **개발 순서대로 펼친 체크리스트**입니다.
> 위에서 아래로 한 항목씩 끝내고 `- [ ]` → `- [x]`로 체크하며 진행하세요.
> 각 항목은 **할 일 / 방법 / 검증** 3줄입니다. **검증을 통과해야 다음 항목**으로 넘어갑니다.

---

## 0. 시작 전 — 대원칙 (3줄만 기억)

1. **공식문서 확인 후 개발.** 기억·추측 금지. Pydantic AI·React Flow·FastAPI·SQLModel은 버전마다 API가 다릅니다 → [Architecture.md 부록 A](./Architecture.md) 링크로 시그니처를 확인하고 작성.
2. **한 PR = 한 개념.** 사용자는 코딩 입문자입니다. 6개 기능을 한 덩어리로 묶지 말고 **한 번에 하나씩** 끝냅니다(이게 v2 재설계의 핵심 교훈 — [Redesign-Proposal.md](./Redesign-Proposal.md)).
3. **5가지 불변식을 안 깬다** ([Architecture.md §2](./Architecture.md)): ① `execute(graph, inputs, emit, …)` 시그니처 ② `emit(node_id, event, data)` 계약 ③ LogEvent 3테이블 ④ 폴링 `GET /runs/{id}?since=` 계약 ⑤ `topo_sort`·`validate_graph` 위상 의미. **모든 신기능은 값(EXCLUDED)·변환(flatten)·핸들러로만 그 위에 얹는다.**

---

## 진행 현황 한눈에

| Phase | 내용 | 상태 |
| --- | --- | --- |
| **0** | deps 범용화 (질문지 → 범용 inputSchema) | ✅ **완료** |
| **1** | 입력 계약 검증 (타입·필수 → 422) | ✅ **완료** |
| **2** | 라우터 (조건 분기, EXCLUDED) | ⬜ |
| **3** | 서브플로우 (조립·중첩, flatten) | ⬜ |
| **4** | 프로덕션 (큐 + 단일 워커) | ⬜ |
| **5** | 루프 (경계 while + maxIterations) | ⬜ |
| **6** | 도구 (Agent에 tools attach) | ⬜ |
| **7** | 프론트 에디터 (Pipeline CRUD API ✅ + 실행 이력 API ✅ — 선행 백엔드 완료) | ⬜ |
| 도입 미정 | SSE 타이핑 · 진짜 병렬/durable | 🟡 보류 |

> **백엔드는 프론트(Phase 7)에 필요한 만큼 완성됨** — Phase 0·1(범용화·입력검증) + Pipeline CRUD API ✅ + 실행 이력 목록 API(`GET /api/runs`) ✅. 이제 남은 건 이 API들을 쓰는 **프론트 에디터**다([Frontend-Design.md](./Frontend-Design.md) 설계 완료). 기능 노드(라우터/서브플로우/루프/도구, Phase 2~6)는 수요에 따라 별도로.

---

## ✅ 완료된 단계 (Phase 0·1 — 백엔드 범용화)

- [x] **Phase 0 — deps 범용화** — *[Architecture.md §4-1·§7](./Architecture.md)*
  - **한 일**: 질문지 전용 `NodeDeps{questionnaire, answers}` → 범용 `NodeDeps{inputs, input_schema, upstream}`. `inject_context`를 `[입력]` 블록으로 일반화(문자열은 그대로, 숫자·불리언·json은 직렬화). `build_deps`가 `inputSchema` + `sampleInputs⊕inputs` 병합. `questionId` → `fieldId`(특정 입력 필드만 집중)로 일반화. `schemas.RunStartRequest.inputs`, `runs.py`, `run_cli.SAMPLE_GRAPH`(질문지 = `type:paragraph` 인스턴스)·테스트 동반 수정.
  - **검증**: `test_executor`·`test_api_runs` end-to-end 통과 + `python -m app.run_cli test` 동일 동작. → "질문지는 범용 시스템 위의 한 인스턴스"가 코드로 증명됨.

- [x] **Phase 1 — 입력 계약 검증** — *[Architecture.md §6·§7](./Architecture.md)*
  - **한 일**: `graph.py`에 입력 타입 표 `_TYPE_TO_JSONSCHEMA`(5종: `text`/`paragraph`/`number`/`boolean`/`json`) + import 시 1회 `_check_type_table()`. `schema_from_fields`(inputSchema → JSON Schema) + `validate_inputs`(맞으면 None, 어긋나면 사람이 읽을 오류). `runs.py`의 `_prepare_run`이 **한 트랜잭션에서** 파이프라인 조회 → 입력 검증(422) → Run 생성(유령 Run 방지 + TOCTOU 차단). `validate_graph`가 미지의 입력 타입도 거부(`ALLOWED_INPUT_TYPES`).
  - **검증**: 잘못된 타입(number 자리에 글자)·필수 누락 입력이 **422**로 거부. 현재 **테스트 54개 전부 통과**.

> **알아둘 점(버그 아님)**: `validate_inputs`는 요청 inputs만 검사하고, 실행 시 `build_deps`는 `sampleInputs`를 병합한다 → *샘플값에만 있는 필수 필드*는 422가 난다(프로덕션 관점에선 올바른 엄격 동작). 플레이그라운드에서 샘플값 실행을 허용할지는 Phase 7에서 결정. ([Architecture.md §6](./Architecture.md))

---

## ▶ 다음 우선순위 (무엇을 먼저 할지 — 골라서 진행)

> 아래는 모두 "나중"으로 합의된 백로그입니다. **Pipeline CRUD API는 ✅ 완료**(맨 아래) → 그 다음 기능 노드(라우터/서브플로우)는 수요에 따라. 급한 것부터 `- [ ]`를 집어 진행하세요.

- [x] **(선행 후보) Pipeline CRUD API** — *[Architecture.md §6](./Architecture.md)*
  - **한 일**: `/api/pipelines` 라우트(GET 목록·POST·GET/{id}·PUT/{id}·DELETE/{id}). 그래프(`toObject()` = `{nodes, edges, viewport}`)를 `Pipeline.graph`에 저장·복원. `app/pipelines.py` 라우터 + `schemas.py` 요청/응답 모델 4개 + `main.py` `include_router`.
  - **두 결정**: ① **저장 시 검증 안 함**(미완성 초안 허용 — 구조 게이트는 `/runs/start`에 그대로). ② **soft delete**(`Pipeline.deleted_at`) — 실행 이력 FK 보존 + FK 500 차단. 목록·조회·실행은 `deleted_at IS NULL`만. soft-deleted 실행 차단 가드 1줄을 `runs.py._prepare_run`에 추가.
  - **검증**: ✅ `test_api_pipelines.py` 11개(저장↔복원·404·목록 제외·부분 수정·description 비우기·무변경 PUT·null graph·soft delete·실행 차단). 전체 **54개 통과**.
  - **⚠️ 1회 마이그레이션**: `deleted_at` 컬럼 추가 → `create_all()`은 기존 테이블에 컬럼을 못 붙이므로 로컬 `dev.db`를 한 번 삭제(운영 데이터 없음, Alembic 불필요).

- [x] **(선행 후보) 실행 이력 목록 API `GET /api/runs`** — *[Architecture.md §6](./Architecture.md) · [Frontend-Design.md §5-5](./Frontend-Design.md)*
  - **한 일**: 로그 화면(Phase 7)의 데이터원을 프론트보다 먼저 백엔드로 떼어냄. `app/schemas.py`에 `RunSummary`(id·pipeline_id·**pipeline_name**·status·created_at·finished_at·total_tokens·total_cost) + `app/runs.py`에 `list_runs` 핸들러(`Run`⨝`Pipeline` join, 최신순, `?pipeline_id=` 필터). 노드별 상세는 빼고 가볍게(상세는 `GET /api/runs/{id}`).
  - **결정**: ① 라우트 `""`를 `/{run_id}`보다 **먼저** 선언(등록 순서 매칭 — `/api/runs`가 `/{run_id}`로 안 잡히게). ② soft-deleted 파이프라인의 실행도 **이력 보존**을 위해 포함(FK 살아 있어 join 성립). ③ 재생(`/runs/{id}/logs` 단계별 타임라인)은 **안 함** — 상세는 `GET /api/runs/{id}`로 충분(⬜ 보류). ④ 읽기 전용이라 **5가지 불변식 불변**, 마이그레이션 없음(새 컬럼 0).
  - **검증**: ✅ `test_api_runs.py` 3개 — `test_list_runs`(빈 목록 → 1건·`pipeline_name` join·status·tokens → `pipeline_id` 필터), `test_list_runs_includes_soft_deleted_pipeline`(소프트 삭제돼도 이력에 남음 — 의도적 비대칭 가드), `test_list_runs_orders_newest_first`(2건으로 최신순 검증). 전체 **54개 통과**.

- [ ] **Phase 2 — 라우터 (조건 분기)** — *[Architecture.md §4·§7](./Architecture.md)*
  - **할 일**: Router 노드 + `EXCLUDED` 값 전파로 "충분하면 A, 부족하면 B" 갈림길. `topo_sort` 불변.
  - **방법**: `EXCLUDED = object()` 모듈 상수. Router의 핸들러가 LLM으로 출구(sourceHandle) 선택 → 선택 안 된 출구 엣지를 `excluded_edges`에 마킹. `gather_upstream_outputs`를 핸들 인지로(엣지가 excluded면 skip). execute 루프는 "incoming ≥1인데 전부 비활성"일 때만 노드를 `EXCLUDED`+`skipped`로. Output 집계는 EXCLUDED 제외.
  - **검증**: 분기 그래프에서 한 출구만 실행, 하류 `skipped`, Output에 구멍 없음.
  - **⚠️ 함정 3가지(검증이 잡음, 반드시 테스트 우선)**: ① `out is EXCLUDED`를 `out is not None`보다 **먼저** 검사(아니면 `json.dumps`에서 터짐). ② skip 술어는 "활성 0개"가 아니라 "**incoming ≥1인데 전부 비활성**"(Input[indegree 0]이 안 죽게). ③ "1줄"이 아니라 **생산자 마킹 + 소비자 핸들 인지 + 루트 예외**의 3-파트 변경 (~40줄). `test_graph`의 `gather_upstream` 테스트도 갱신.

- [ ] **Phase 3 — 서브플로우 (조립·중첩)** — *[Architecture.md §4·§7](./Architecture.md)*
  - **할 일**: 저장된 파이프라인을 **1개 노드(Subflow)** 로 재사용. UI는 접힌 박스, 실행은 단일 DAG.
  - **방법**: `flatten_graph(graph, load_pipeline)`(순수 함수)를 `execute` 첫 줄에서 호출 — Subflow 노드를 자식 nodes/edges로 치환(자식 id에 `{subflowId}/` 접두사, 자식 Input/Output을 부모 엣지에 splice). `load_pipeline`은 `execute`의 **선택 인자**(seam 순수성, CLI/테스트는 미주입 no-op). IO 계약 SSOT = 자식 Input → `GET /api/pipelines/{id}/io`로 스키마 fetch(부모에 복제 금지).
  - **검증**: 부모-자식 2단계가 단일 DAG로 펼쳐져 실행, node_id 접두사로 폴링됨.
  - **⚠️ 안전핀 필수**: `MAX_SUBFLOW_DEPTH`(예 5) + 방문한 pipelineId 집합으로 순환 호출 탐지(무한 재귀 방지) → 초과 시 ValueError.

- [ ] **Phase 4 — 프로덕션 (자동 실행)** — *[Architecture.md §13](./Architecture.md)*
  - **할 일**: 외부 서비스가 저장된 워크플로우를 자동 실행. 큐 = Run 테이블 재사용 + **단일** 크론 워커.
  - **방법**: `Run`에 `graph_snapshot`(enqueue 시점 graph 박제) + `status="pending"` 추가(**Alembic 마이그레이션 1회**). `/api/runs/start`에 `mode="enqueue"`. `app/worker.py`(`python -m app.worker`)가 pending을 `UPDATE…WHERE status='pending'` rowcount로 claim → 같은 `execute()` 실행 → `runs.py` 마감 로직 재사용. 내부 API 키.
  - **검증**: enqueue된 pending Run을 워커가 done으로 마감 + 실행 중 파이프라인 편집해도 snapshot 고정(재현·감사).
  - **⚠️ 입문자 주의**: 다중 워커(`FOR UPDATE SKIP LOCKED`·멱등키)는 **하지 않는다**(디버깅 어려움) — 단일 워커로 시작, 부하 확인 후로 미룸.

- [ ] **Phase 5 — 루프 (재질문↔재추출)** — *[Architecture.md §4·§7](./Architecture.md)*
  - **할 일**: Loop 노드가 자식 파이프라인을 **경계 while**로 반복("충분" 신호 나오면 종료).
  - **방법**: Loop 핸들러가 `for i in range(maxIterations): out = await execute(body, …); if satisfies(out, until): break; current_inputs = remap(out)`. `until` 조건은 검증된 body Output 스키마에 의존.
  - **검증**: `until` 충족 또는 `maxIterations` 도달로 종료(무한 루프 없음).
  - **⚠️ 함정**: `maxIterations` **필수**(timeout은 노드 1회 상한이지 루프 횟수 상한이 아님). 사이클 엣지로는 절대 안 됨(topo_sort가 죽음). `ModelRetry`(per-agent 게이트)와 혼동 금지.

- [ ] **Phase 6 — 도구 (외부 시스템 연동)** — *[Architecture.md §4](./Architecture.md)*
  - **할 일**: Agent가 외부 함수(검색·메일 등)를 호출. **Tool 노드를 만들지 않고** Agent에 attach.
  - **방법**: `TOOL_REGISTRY: dict[str, Tool]`(개발자가 코드로 등록) + Agent `data.tools=[id]` → `build_agent`가 `agent.tool(...)`로 attach. 비개발자는 우 패널 체크박스로 토글.
  - **검증**: 도구 호출이 `Run.total_tokens`에 집계.
  - **⚠️ 함정**: 도구 안에서 다른 에이전트를 부르면(agent delegation) `child.run(..., usage=ctx.usage)`로 토큰을 넘겨야 합산이 안 깨짐.

- [ ] **Phase 7 — 프론트 에디터 (비개발자 사용)** — *[Architecture.md §3·§8](./Architecture.md)*
  - **할 일**: `<ReactFlowProvider>` + 좌 Palette / 중 Canvas / 우 PropertyPanel. 커스텀 노드(Input·Agent·Output + 라우터/서브플로우). **폼 기반 스키마 빌더**(inputSchema·outputSchema를 클릭으로). Subflow 팔레트 DnD. `isValidConnection`. LogsPage(폴링 라이브 + seq 재생).
  - **방법**: Vite+React+TS+`@xyflow/react`+shadcn. [Architecture.md §8 프론트 함정 체크리스트](./Architecture.md) 필독(`nodeTypes` 모듈 스코프, `nodrag`, `updateNodeData`만, sourceHandle 고유 id 등). 데스크톱 전제.
  - **검증**: 비개발자가 캔버스에서 `Input → Agent → Output`을 직접 만들고 실행 → 노드 `running→done` + 재질문 목록 생성.

---

## 도입 미정 (검토 후 결정) 🟡

> 필요성이 확인되면 그때 별도 설계. 공통: MVP의 `execute()`·노드·LogEvent·폴링 **계약은 그대로 두고** 갈아끼우는 구조라 나중에 비용이 작습니다.

- 🟡 **실시간 타이핑(SSE)**: 폴링 → SSE 토큰 스트리밍(ChatGPT식 타이핑). `emit`만 큐+`StreamingResponse`로 교체. 판단 기준: "노드별 running/done"으로 부족하고 토큰 단위 진행이 꼭 필요할 때.
- 🟡 **진짜 병렬 / durable resume**: 갈래가 많아 순차가 너무 느리거나 중단-재개가 필요할 때 — `execute()` 내부만 교체(병렬) 또는 Agent를 `TemporalAgent`로 래핑(durable). UI·로그 계약 불변. ([Architecture.md 부록 C](./Architecture.md))
