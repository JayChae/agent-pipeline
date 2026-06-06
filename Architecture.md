# agent-system 아키텍처 설계서

> 마우스 드래그앤드롭으로 Pydantic AI 에이전트·툴을 배치·연결하고, LLM 워크플로우를
> 시각적으로 설계·실행·모니터링하는 웹 기반 노드 에디터.

| 항목      | 내용                                                                                                  |
| --------- | ----------------------------------------------------------------------------------------------------- |
| 문서 상태 | 설계 확정 (구현 전)                                                                                   |
| 작성일    | 2026-06-06                                                                                            |
| 대상 독자 | 개발자 중심 — 입문자는 **부록 B 용어 설명**과 [비개발자용 문서](./Architecture_non_developers.md) 병행 |
| 1차 목표  | 소장(訴狀) 질문지에 대한 **재질문(follow-up) 생성 파이프라인**                                        |

---

## 0. 한눈에 보기 (TL;DR)

- **프론트엔드**: React + Vite + TS + `@xyflow/react`(React Flow v12) + Tailwind/shadcn — 드래그앤드롭 캔버스.
- **백엔드**: FastAPI + Pydantic AI + SQLite(SQLModel) — 노드를 런타임에 Agent로 만들어 실행.
- **실행 엔진**: 그래프 라이브러리 없이 **얇은 커스텀 실행기**(위상정렬 + 노드별 Agent 실행, ≈100줄).
- **실시간**: **폴링**(브라우저가 ~1초마다 `/runs/{id}`를 GET)으로 노드별 상태/결과 표시 → 배관 최소. 타이핑 효과(토큰)가 필요해지면 나중에 SSE로 업그레이드
- **노드**: **범용 Agent 노드 1종**을 조립. 역할은 **프롬프트 + 출력 스키마(UI에서 JSON으로 정의)** 로만 구분 → 같은 스키마를 `jsonschema`로 돌려 검증·자동 재시도(§4).
- **흐름**: `Input → Agent(들) → Output` 단방향. 루프·되돌림 없음 → 그래프는 항상 DAG. **갈래(fan-out)·합치기(fan-in)도 지원** — 한 Input에서 질문별로 갈라졌다가 통합 에이전트로 다시 모이는 구조 가능(§4 "갈래 파이프" 예시). MVP는 **순차 실행**(노드 하나씩, 병렬은 Phase 6).
- **로그**: 모든 로그·비용을 **자체 LogsPage에서 관리**(외부 서비스 불필요). DB엔 노드별 상태(running/done)·최종 출력에 더해 **요약 지표(토큰·비용·소요시간·재시도)를 노드당 1행**으로 저장(토큰 *델타*는 미저장 → 행 폭증 방지).
- **개발 원칙**: 모든 구현은 **공식문서를 확인한 뒤** 진행한다(추측 금지).
- **설계 철학**: 의존성 최소, 새 개념 최소, UI 데이터(`{nodes, edges}`)를 백엔드가 1:1로 소비.

전체 데이터 흐름:

```
[브라우저]                                   [FastAPI 서버]
React + @xyflow/react 캔버스                  /api/pipelines    (CRUD)
  ├ 좌: 노드 팔레트(드래그)  POST graph+answers  /api/runs/start   (run_id 즉시 반환, 백그라운드 실행)
  ├ 중: 캔버스(노드 연결)   ─────────────────▶  /api/runs         (실행 이력)
  └ 우: 속성 패널(노드 편집)  ◀──1초 폴링(GET)──  /api/runs/{id}    (노드별 상태/결과)
                                                  │               /api/runs/{id}/logs (재생)
                                                  ▼
                          asyncio.create_task → executor.execute(graph, inputs, emit)
                            1) 그래프 검증(Input/Output 각 1개) + 위상정렬(Kahn) + 사이클 검출
                            2) 노드 순회 → agent_factory가 Agent 생성
                            3) agent.run()으로 1회 실행 (MVP는 토큰 스트리밍 없음)
                            4) emit → 노드 상태(running/done/error)를 LogEvent 1행으로 기록
                                                  │
                                                  ▼
                                        SQLite (SQLModel): Pipeline / Run / LogEvent
                                        (프론트 폴링이 이 상태를 읽어 캔버스 갱신)
```

---

## 1. 배경 (왜 만드는가)

회사 서비스는 고객에게 **소장 작성을 위한 질문지**를 던지고 답변을 받는다. 답변이 불충분할 때
**재질문을 생성**해 빈틈을 메우는 판단을 지금은 사람이 매번 직접 한다.

이 판단 과정을 **시각적으로 설계·실행**할 수 있게 하는 것이 목표다. 캔버스에 에이전트 노드를 놓고
선으로 연결해 워크플로우를 만들고, 실행하면 각 노드 위에 실시간 상태/출력이 흐르며,
결과와 로그를 나중에 다시 볼 수 있다.

**1차 목표**: 에디터에서 `질문지 입력(Input) → 범용 Agent(들) → 결과(Output)` 파이프라인을 만들고,
얇은 답변을 넣었을 때 부족한 부분에 대한 **재질문 목록**이 생성되어 화면에 표시되는 것을 end-to-end로 확인.

**기존 환경과의 정합성** — 새 서비스는 회사의 기존 관행을 따른다.

- Python은 이미 사용 중(`rpa/` 서비스): `python-dotenv` + `OPENAI_API_KEY`로 OpenAI 호출(`rpa/rpa_utils/open_ai.py`), 법률 도메인 모듈(`rpa/e_lawsuit/`) 존재.
- 프론트는 Tailwind + shadcn을 이미 사용(`vwsFront/components.json`).

---

## 2. 핵심 기술 결정과 근거

| 항목        | 결정                                                               | 이유                                                                                                                                                                                                                                                  |
| ----------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 실행 엔진   | **얇은 커스텀 실행기** (pydantic-graph 미사용)                     | UI가 내놓는 `{nodes, edges}` JSON을 그대로 1:1 소비. 새 개념 없음. pydantic-graph 안정판은 엣지를 *파이썬 타입 주석*에 박는 구조라 UI 데이터와 맞지 않고(런타임 메타프로그래밍 필요), 데이터로 엣지를 만드는 GraphBuilder는 아직 **실험판(2.0 beta)** |
| LLM 제공자  | **둘 다 — 노드별 드롭다운 선택**                                   | `anthropic:claude-...` / `openai-chat:...` 문자열만 바꾸면 됨. 추가 비용 거의 0                                                                                                                                                                       |
| 노드 모델   | **범용 Agent 노드 1종**                                            | 도메인 특화 노드도, 프리셋·템플릿 개념도 없다. 역할은 우 패널의 프롬프트·출력 스키마 설정으로만 구분 → 노드 타입 1개. 파이프라인은 단방향 DAG(루프 없음)                                                                                              |
| 출력 타입   | **UI JSON 스키마 → StructuredDict + output_validator(jsonschema)** | Pydantic AI 강점(출력 검증·자동 재시도)을 살리되 UI 자유도 유지. StructuredDict는 검증을 안 하므로(공식문서), 같은 JSON 스키마를 `jsonschema`로 돌려 직접 검증·재시도                                                                                 |
| 질문지 출처 | **Input 노드에 직접 입력**                                         | 외부 의존성 0, MVP를 가장 빨리 검증                                                                                                                                                                                                                   |
| 실시간 통신 | **폴링**(1초 GET) — MVP                                            | 노드 상태/결과만 보이면 충분. 배관 최소(Queue·SSE·sentinel 불필요). 타이핑 효과(토큰)가 필요하면 `emit`만 SSE로 바꿔 업그레이드(로드맵 §10 SSE 단계)                                                                    |
| 저장소      | **SQLite + SQLModel**                                              | 클래스 1개 = 테이블 + 검증. 입문자가 배울 게 가장 적음. 그래프는 JSON 컬럼에 통째 저장                                                                                                                                                                |
| 프론트 빌드 | **Vite + React + TypeScript**                                      | 빠르고 현대적                                                                                                                                                                                                                                         |
| 인증/사용자 | **MVP는 단일 내부 사용자, 인증 없음**                              | 내부 도구. 나중에 User 테이블 추가는 쉬움(§9 참고)                                                                                                                                                                                                    |

> **확장 보험**: 실행 로직을 **단일 seam** `execute(graph_def, inputs, emit)` 뒤에 숨긴다. `emit`은 MVP에선 **LogEvent 기록**(폴링이 읽음),
> 나중에 SSE 타이핑이 필요하면 **큐로 흘려보내기**로 바뀐다. 진짜 병렬 실행/durable resume이 필요해지면 _이 함수 내부만_ pydantic-graph로 교체.
> UI·API·로그 계약은 바뀌지 않는다.

> **개발 원칙(중요)**: 모든 구현은 라이브러리 **공식문서를 직접 확인한 뒤** 작성한다. Pydantic AI·React Flow·FastAPI·SQLModel은
> 버전에 따라 API가 달라지므로, 기억이나 추측이 아니라 부록 A의 공식문서로 시그니처·동작을 확인하고 진행한다.

### 왜 pydantic-graph를 안 쓰는가 (정직한 비교)

- **안정판(BaseNode) API**: 노드의 `run()` *반환 타입 주석*으로 엣지(그래프 위상)를 정의한다.
  즉 그래프 모양이 **파이썬 소스코드에 정적으로** 박힌다. UI는 소스코드 주석을 생성할 수 없으므로,
  매핑하려면 런타임에 클래스/타입을 합성하는 메타프로그래밍이 필요 — 입문자에게 가혹하고 미니멀리즘에 반함.
- **베타(GraphBuilder) API**: 엣지를 *데이터*로 조립(`g.edge_from(a).to(b)`)할 수 있어 UI와 형태가 맞지만,
  아직 실험판이라 API가 변할 수 있고, 베타에는 **상태 영속(resume) 기능이 아직 없다**.
- **결론**: 1차 목표는 "범용 에이전트 몇 개를 잇는 선형 파이프라인"이라 그래프 엔진이 필요 없다.
  `for` 루프 + `dict` + 정렬로 충분하며, 한 화면에서 전체 흐름을 따라가고 `print`로 디버깅할 수 있다.

---

## 3. 폴더 구조

```
agent-system/
├─ backend/
│  ├─ app/
│  │  ├─ main.py            # FastAPI 앱 + CORS + 고아 리퍼 + 라우터 등록(runs.py)
│  │  ├─ models.py          # SQLModel: Pipeline / Run / LogEvent
│  │  ├─ db.py              # 엔진 + 세션 + 시작 시 create_all + PRAGMA journal_mode=WAL
│  │  ├─ schemas.py         # 요청/응답 Pydantic 모델
│  │  ├─ runs.py            # /api/runs/* 라우터 + 백그라운드 실행·증분 폴링·취소·타임아웃 (A4)
│  │  ├─ executor.py        # execute(graph, inputs, emit, timeout) seam + 노드 루프(run_node 분기)
│  │  ├─ graph.py           # validate_graph + 위상정렬(Kahn) + 사이클 검출 + upstream 수집 + build_deps
│  │  ├─ agent_factory.py   # node.data -> pydantic_ai.Agent (범용 빌드 + JSON 스키마→validator)
│  │  ├─ metrics.py         # Agent 결과 -> 요약지표(토큰·비용·재시도) 추출. 순수함수, DB 무관
│  │  └─ runlog.py          # 노드 상태 LogEvent 기록 + seq 채번 (폴링이 읽는 상태). SSE는 나중 단계
│  ├─ .env.example          # ANTHROPIC_API_KEY=, OPENAI_API_KEY=
│  └─ pyproject.toml        # 의존성
├─ frontend/
│  ├─ src/
│  │  ├─ main.tsx, App.tsx
│  │  ├─ components/ui/...        # shadcn (sidebar, data-table 등)
│  │  ├─ editor/                # 에디터 본체 — pages/EditorPage(②)가 렌더. 부품 많아 별도 폴더
│  │  │  ├─ Editor.tsx            # 3열 레이아웃 + <ReactFlowProvider> (EditorPage가 렌더하는 본체)
│  │  │  ├─ Palette.tsx           # 좌: 드래그 가능한 노드 목록
│  │  │  ├─ PropertyPanel.tsx     # 우: 선택 노드 data 편집
│  │  │  ├─ nodeTypes.ts          # 모듈 스코프 nodeTypes 등록 (중요!)
│  │  │  └─ nodes/
│  │  │     ├─ InputNode.tsx
│  │  │     ├─ AgentNode.tsx        # 범용 Agent (프롬프트+출력 스키마로 역할 정의)
│  │  │     └─ OutputNode.tsx
│  │  ├─ pages/                   # 페이지(라우트) 3개 = 한 곳에
│  │  │  ├─ PipesPage.tsx         # ① 파이프 목록 (data-table CRUD)
│  │  │  ├─ EditorPage.tsx        # ② 얇은 껍데기 → editor/Editor.tsx 렌더
│  │  │  └─ LogsPage.tsx          # ③ 실시간/재생 로그
│  │  ├─ lib/
│  │  │  ├─ api.ts                # axios CRUD
│  │  │  ├─ poll.ts             # axios로 /runs/{id} ~1초 폴링 (SSE는 나중 단계)
│  │  │  └─ types.ts              # 노드 data 타입 (discriminated union)
│  │  └─ index.css                # @import "tailwindcss"; + @xyflow/react/dist/style.css
│  ├─ vite.config.ts(@tailwindcss/vite 플러그인), components.json   # Tailwind v4: tailwind.config.js 없음(CSS @theme)
│  └─ package.json
└─ README.md
```

> **페이지(라우트)는 3개**, 모두 `pages/`에: ① **PipesPage**(`/`) 파이프 목록 → ② **EditorPage**(`/editor/:id?`) 만들기·수정 → ③ **LogsPage**(`/logs`) 로그.
> `App.tsx`가 `react-router-dom`으로 이 셋을 라우팅한다. ②의 **EditorPage는 얇은 껍데기**이고, 부품 많은 본체(`editor/Editor.tsx` + 팔레트·속성패널·노드 3종)는 `editor/` 폴더에 둔다.

레이어별 책임:

1. **Frontend 캔버스** — 드래그앤드롭 에디터, 노드별 실시간 상태 표시. 그래프 레이아웃의 source of truth.
2. **Frontend 상태/폴링** — `useNodesState/useEdgesState`(zustand 없음). 우 패널은 `updateNodeData`로 편집, 실행 시 ~1초 폴링 수신 → `updateNodeData(nodeId, …)`로 **그 노드만** 리렌더.
3. **API (FastAPI)** — 얇은 HTTP 경계. CRUD + run 시작(백그라운드) + 상태 폴링 + 로그 재생. 비즈니스 로직은 executor에 위임.
4. **Executor** — ≈100줄 핵심. 위상정렬 + 노드 루프 + 상태 이벤트(running/done/error) 정규화. 단일 seam `execute()`.
5. **Agent factory** — `node.data` → `pydantic_ai.Agent` 런타임 생성.
6. **Persistence** — 그래프/입력은 JSON 컬럼으로 통째 저장. 노드 상태/출력 = LogEvent 행(폴링·재생이 읽는 동일 소스, §5·§8).

---

## 4. 노드 종류 (MVP 3종: Input · Agent(범용) · Output)

> 공통 규칙: 모든 노드 `data`에 런타임 필드 `status`(`idle`|`running`|`done`|`error`)와 `output`이 있다.
> 실행 중 **프론트가 ~1초 폴링으로 받아** `updateNodeData`로 채운다. 노드 안의 `<input>/<textarea>`에는 반드시 `className="nodrag"`
> (없으면 입력 대신 노드가 끌려감).
> 저장(`toObject()`) 시 이 **런타임 필드(`status`/`output`)는 제외**한다 — 영속 그래프엔 설계만 담고, 실행 상태의 source는 LogEvent다(§5).

### (1) Input / 질문지 입력 — 시작 노드 (파이프당 1개)

- **역할**: 질문지 + 고객 답변을 보관하고 deps로 하류 노드에 노출.
- **입력**: 없음(루트). 실행 시 `/runs/start` 바디의 `{ answers }`가 이 노드 data에 병합됨(**실행 답변이 우선** — 우 패널 샘플 답변은 플레이그라운드 기본값일 뿐 덮어써진다).
- **출력(deps)**: `{ questionnaire: [{id, question}], answers: {questionId: answerText} }`.
- **우 패널 설정**: 질문 목록 편집(`{questionId, questionText}` 리스트), (플레이그라운드용) 샘플 답변. 모델/프롬프트 없음.

### (2) Agent / 범용 LLM 노드 — **시스템의 핵심**

도메인 특화 노드(예전의 Question Agent·Validator)를 따로 만들지 않는다. **노드 타입은 이 하나**이고,
역할(추출/생성/검토)은 **우 패널에서 프롬프트 + 출력 스키마를 설정**하는 것만으로 정해진다. 별도 프리셋·템플릿 개념 없음.

- **역할**: deps(질문지+답변)와 상류 노드 출력을 받아, 설정된 프롬프트로 LLM을 1회 실행하고 결과를 구조화 출력.
- **입력 (모두 `deps` 한 통로로 — 역할=프롬프트 / 데이터=deps 분리)**:
  - `deps`(질문지+답변+**상류 출력**) — `deps_type`(`NodeDeps`)에 담아 **하나의 `@agent.system_prompt(ctx)`로 사람이 읽기 좋은 블록으로 주입**(프롬프트 문자열에 박지 않음). 구현은 §7.
  - 상류 노드 출력 — `gather_upstream_outputs`(직속 상류=들어오는 엣지의 출발 노드)로 모아 `deps.upstream`에 실음. 선형 체인에선 "바로 앞 노드 1개", **합치기(fan-in) 노드에선 들어오는 엣지 수만큼 여러 개**(예: 통합검수 에이전트가 갈래 5개 출력을 한꺼번에 받음). **`upstream` 키는 label이므로 label이 겹치면 한 갈래 출력이 조용히 덮어써진다 → `validate_graph`가 Agent 노드 label 고유성을 강제(중복 시 ValueError).**
  - (선택) `questionId` — 노드가 **특정 질문 하나에만 집중**하게 하는 필터. 설정하면 deps의 질문지·답변을 그 질문만 남겨 주입, 비우면 전체(예: 통합검수). 갈래 파이프(아래)의 핵심 장치.
  - 우 패널 systemPrompt(=task 지시)는 `Agent(system_prompt=...)`로 **따로** → 사용자 프롬프트엔 "무엇을 하라"만, 데이터 나열은 deps가 담당. **사용자 프롬프트는 `node.data.userPrompt`(선택)에서 가져오고, 비우면 기본 트리거 문구로 폴백**(A3 확정 — systemPrompt가 역할을, deps가 데이터를 담으므로 userPrompt는 얇아도 됨).
- **출력(타입 지정)**: 우 패널에서 **출력 스키마를 JSON으로 정의** → `StructuredDict(json_schema)`로 빌드. StructuredDict는
  스스로 검증하지 않으므로(공식문서: 받은 JSON을 검증하지 않음), **같은 JSON 스키마로 `@agent.output_validator`를 만들어 `jsonschema.validate(data, schema)`로 검증**하고
  실패 시 `ModelRetry`로 재시도(`retries`)한다 → JSON 스키마 1개가 "모델 지시 + 결과 검증" 둘 다 담당. node id 키로 `outputs`에 저장.
- **우 패널 설정**: label / **model 드롭다운** / systemPrompt / **(선택) userPrompt** / outputSchema(JSON) / retries / **(선택) questionId 드롭다운**. — 노드 설정 = 이게 전부.
  - model 후보: `anthropic:claude-sonnet-4-6`, `anthropic:claude-opus-4-8`, `anthropic:claude-haiku-4-5`, `openai-chat:<보유 모델 id>`.
  - **questionId**: Input 노드의 질문 목록에서 고른다. 설정 시 이 에이전트는 그 질문·답변만 본다(나머지 질문은 deps에서 제외). 통합/집계 에이전트는 비워서 전체를 보게 한다. — 노드 타입은 그대로 1종, **설정만으로 "질문별 담당"을 표현**.
- **역할은 설정으로 정의** (예시 — 프롬프트+스키마만 다르게 두면 됨):
  - _재질문 생성_: 부족분을 메울 재질문 목록 생성 → 출력 `{ missing_info: string, followup_questions: string[] }`.
  - _정보 추출_: 답변에서 핵심 정보 추출 → 출력 `{ fields: { <키>: string } }`.
  - _충분성 검토_: 충분한지 한 번 판정 → 출력 `{ is_sufficient: bool, notes: string }`.
  - 순수 텍스트만 필요하면 outputSchema를 비워 `output_type=str` → 더 단순한 `agent.run()`(MVP는 토큰 스트리밍 없음).

### (3) Output / 결과 — 종료 노드 (파이프당 1개)

- **역할**: 상류 출력들을 모아 run의 최종 결과로. 보통 모든 Agent 출력을 한 리스트/딕트로 집계.
- **출력**: `final_result`(JSON) → Run에 저장 + 로그 페이지 노출.

> **1차 목표 파이프라인** = `Input → Agent(재질문 생성, 질문항목별로 여러 개 가능) → Output`.
> 질문지 검토를 더 정교하게 하려면 `Input → Agent(추출) → Agent(생성) → Agent(검토) → Output`처럼
> 같은 노드의 프롬프트·출력 스키마만 바꿔 잇는다. **새 노드 타입은 필요 없다.**

#### 갈래 파이프 예시 — "손해배상 질문지 파이프" (fan-out → fan-in)

질문지에 질문이 N개일 때, **질문마다 따로 갈래를 만들어** 각자 검토·재질문하고, 마지막에 **통합검수 에이전트**로 다시 모은다.

```
                  ┌→ 질문1 에이전트 → 질문1 재질문 에이전트 ┐
질문지 Input ─────┼→ 질문2 에이전트 → 질문2 재질문 에이전트 ┼→ 통합검수 → Output
 (N개 질문/답변)   └→ … (질문N까지)              …       ┘  에이전트
```

- **새 노드 타입 0개**: 전부 같은 Agent 노드. 갈래 구분은 각 노드의 **questionId**(자기 질문만 집중)와 **프롬프트·출력 스키마**로만 한다.
  - _질문k 에이전트_(questionId=k): 그 답변의 충분성 판정/정보 추출 → 예 `{ is_sufficient, notes }`.
  - _질문k 재질문 에이전트_(questionId=k): 상류(질문k 에이전트) 출력 + 그 답변을 보고 재질문 생성 → `{ missing_info, followup_questions[] }`.
  - _통합검수 에이전트_(questionId 비움): 갈래 N개의 출력을 `deps.upstream`으로 한꺼번에 받아 중복 제거·우선순위·일관성 검토 → 최종 재질문 목록.
- **그래프 모양**: Input은 outgoing N개(fan-out), 통합검수는 incoming N개(fan-in). 둘 다 DAG라 `validate_graph`(Input 1·Output 1)·`topo_sort`를 그대로 통과 — **실행 엔진 수정 불필요**.
- **실행**: MVP는 순차(노드 하나씩, §7). 갈래가 많으면 LLM 호출이 줄줄이 이어져 느릴 수 있다(병렬은 Phase 6).

---

## 5. 데이터 모델 (SQLModel, 3 테이블)

```python
# models.py
from datetime import datetime, timezone

def utc_now() -> datetime:                        # SQLite는 타임존을 저장 못 함(읽으면 naive로 돌아옴)
    return datetime.now(timezone.utc).replace(tzinfo=None)   # → naive UTC로 통일(비교 시 TypeError 방지)

class Pipeline(SQLModel, table=True):       # 저장된 워크플로우
    id: int | None = Field(default=None, primary_key=True)
    name: str
    description: str | None = None
    graph: dict = Field(sa_column=Column(JSON))   # toObject() = {nodes, edges, viewport}
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

class Run(SQLModel, table=True):            # 1회 실행
    id: int | None = Field(default=None, primary_key=True)
    pipeline_id: int = Field(foreign_key="pipeline.id", index=True)
    status: str = "running"                       # running | done | error
    inputs: dict = Field(default_factory=dict, sa_column=Column(JSON))   # 질문지 답변
    final_result: dict | None = Field(default=None, sa_column=Column(JSON))
    error: str | None = None
    total_tokens: int = 0                         # run 전체 토큰 합 (이력·비용 표시용)
    total_cost: float = 0.0                       # tokens × 모델 단가 합 (자체 비용 관리)
    created_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None

class LogEvent(SQLModel, table=True):       # 실행 이벤트 1개 = 1행 (노드 상태 등)
    # (run_id, seq) 복합 인덱스 — 폴링/재생은 늘 "한 run의 이벤트를 seq순"으로 읽으므로
    # 증분 조회(seq > since)를 인덱스만으로 처리(run_id 단독 조회도 커버). A4 확정.
    __table_args__ = (Index("ix_logevent_run_seq", "run_id", "seq"),)
    id: int | None = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="run.id")     # 단독 index 제거 — 위 복합 인덱스가 대신
    seq: int                                      # run 내 증가 순번 (재생 정렬용)
    node_id: str
    event: str                                    # node_status | tool | done | error  (token은 SSE 단계)
    data: dict = Field(sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utc_now)
```

> **주의**: JSON 컬럼은 **새 dict로 재할당** 후 commit해야 변경이 반영된다(제자리 수정 금지).
> 그래프는 노드 종류마다 모양이 달라 반정형이므로 **관계형 테이블로 쪼개지 않고** JSON으로 통째 저장한다.

> **시각(datetime) — naive UTC 통일** (A1 구현 시 확인): SQLite는 타임존을 저장하지 못해 tz-aware로 넣어도 **읽을 때 naive로 돌아온다** → 그대로 두면 나중에 aware now()와 비교/뺄셈 시 `TypeError: can't compare offset-naive and offset-aware`. 그래서 위 `utc_now()`로 **처음부터 naive UTC**로 통일한다(쓰기·읽기 모두 naive라 항상 비교 가능).
> **외래키 — `PRAGMA foreign_keys=ON` 필수** (A1 구현 시 확인): SQLite는 FK가 **기본 OFF**라, `foreign_key=` 선언만으로는 강제되지 않는다(없는 `pipeline_id`로도 Run이 들어감). 연결마다 `PRAGMA foreign_keys=ON`을 켜야 실제로 강제된다(§7, db.py의 connect 리스너).

> **로그 입자**: MVP(폴링)는 노드별 **상태(running/done)·최종 출력**과 **요약 지표**를 LogEvent로 남긴다 → 노드당 몇 행(행 폭증 없음).
> `done` 이벤트의 `data`에 `{ status, output, tokens, cost, duration_ms, attempts }`를 함께 기록한다(토큰은 Pydantic AI **`result.usage`**(v1.106에서 메서드 아닌 **속성**, A3 확정)의 `total_tokens`에서, 비용은 `genai_prices.calc_price`로, attempts는 메시지 기록의 `RetryPromptPart` 개수 +1). run 합계는 Run.`total_tokens`·`total_cost`로 적재 → 이력 목록에서 run별 비용을 한눈에. (`done` data에 `status:"done"`을 함께 실어 폴링이 모든 노드에서 `data.status`로 상태를 균일하게 읽게 함, A3 확정. **error 이벤트의 data에도 `status:"error"`+`message`를 실어** 같은 균일 규칙을 따른다 → 폴링이 분기 없이 읽고, 취소·실패·타임아웃 노드가 모두 `error`로 표시됨. data에 status가 없는 구버전 행은 폴링이 event 종류로 보정. A4 확정.)
> 폴링·재생 모두 이 행을 읽어 같은 화면(**자체 LogsPage**)을 그린다 → **모든 로그·비용 관리가 이 사이트 안에서** 끝난다(외부 서비스 불필요). (토큰 *델타* 저장은 SSE 타이핑 단계에서만, 그때도 노드 종료 시 최종 텍스트 1행만.)

---

## 6. API 엔드포인트 (최소)

| 메서드 | 경로                  | 용도                                                                                                                                                                                           |
| ------ | --------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET    | `/api/pipelines`      | Pipes 목록 (클라 검색/필터/페이지네이션)                                                                                                                                                       |
| POST   | `/api/pipelines`      | 생성 `{ name, graph }` (graph = `toObject()`)                                                                                                                                                  |
| GET    | `/api/pipelines/{id}` | 에디터로 그래프 로드                                                                                                                                                                           |
| PUT    | `/api/pipelines/{id}` | 저장 (이름/그래프)                                                                                                                                                                             |
| DELETE | `/api/pipelines/{id}` | 삭제                                                                                                                                                                                           |
| POST   | `/api/runs/start`     | **`{run_id}` 즉시 반환**. 바디 `{ pipeline_id, answers }`. Run 생성 → executor를 **백그라운드 task로 시작**(노드 상태를 LogEvent에 기록). 플레이그라운드도 동일 엔드포인트(임시 graph+answers) |
| GET    | `/api/runs/{id}`      | **폴링**: run 상태 + 노드별 최신 상태/출력 (프론트가 ~1초마다 호출). **증분(A4)**: `?since=<seq>`면 이후 바뀐 노드만 + `cursor`(다음 호출 `since`로 echo), 생략 시 전체(하위호환)                                                                                                                            |
| POST   | `/api/runs/{id}/cancel` | 실행 중 백그라운드 task를 `task.cancel()` (비용 안전핀 §11). 멱등 — 이미 끝났거나 모르는 id면 `{cancelled: false}`. (A4) |
| GET    | `/api/runs`           | 실행 이력 (Logs)                                                                                                                                                                               |
| GET    | `/api/runs/{id}/logs` | 과거 run 재생 (seq 정렬, 라이브와 동일 모양)                                                                                                                                                   |

---

## 7. 실행 엔진 동작

```python
# graph.py — UI 데이터를 그대로 소비
def validate_graph(graph) -> None:           # 실행 전 최소 검증: Input 1개·Output 1개 존재, 빈 그래프 거부, Agent label 고유(fan-in 덮어쓰기 방지), 모든 엣지 양끝이 실제 노드(끊긴 엣지 거부 — 안 막으면 topo_sort가 KeyError로 죽음). 위반 시 ValueError(명확한 메시지)
def topo_sort(nodes, edges) -> list[node]:   # Kahn 알고리즘. 사이클이면 ValueError

# executor.py — 단일 seam. emit 시그니처는 emit(node_id, event, data)(LogEvent 1행).
# model_override는 테스트/CLI에서 TestModel 주입용(executor가 agent를 내부 생성해
# 인스턴스 .override가 불가 → agent.run(model=...) 경로, 기본 None=노드 자기 모델). A3 확정.
async def execute(graph: dict, inputs: dict, emit, model_override=None, timeout=None):  # timeout: 노드 wall-clock 상한(§11, A4)
    validate_graph(graph)                                # Input/Output 각 1개 확인 (없으면 명확한 ValueError)
    order = topo_sort(graph["nodes"], graph["edges"])
    deps = build_deps(find_input_node(graph), inputs)   # 질문지 + 답변
    outputs: dict[str, Any] = {}
    for node in order:                                   # 위상정렬 순서대로 노드당 1회
        upstream = gather_upstream_outputs(node, graph["edges"], outputs, nodes_by_id)
        try:
            outputs[node["id"]] = await run_node(node, deps, upstream, emit, model_override)
        except Exception as e:                           # 중간 노드 실패
            e.partial_outputs = outputs                  # 지금까지 성공한 노드 출력 보존(부분 결과)
            e.failed_node = node["id"]                    # 어디서 멈췄는지(아래 '실패 마감'이 읽음)
            await emit(node["id"], "error", {"status": "error", "message": str(e)})  # error 표시(status 동봉→폴링 통일, A4)
            raise                                        # 파이프라인 중단(핸들러가 부분결과+error 저장)
    return outputs[find_output_node(graph)["id"]]        # final_result(정상 종료)
```

`run_node`는 노드 종류로 분기(Input/Agent/Output) → `agent_factory.build_agent(node.data)`로 **범용 Agent**를 생성 →
MVP는 `agent.run()`으로 **1회 실행**하고, 시작·종료에 `emit`으로 노드 상태(running/done)를 남긴다. 모든 Agent 노드는 동일 엔진으로
실행되며, 역할 차이는 프롬프트·출력 스키마뿐이다. (반복 없음 → 위상정렬 순서대로 노드당 1회 실행. 토큰 단위 emit은 SSE 단계.)
종료 시 요약지표(토큰·비용·재시도)는 **`metrics.py`의 순수함수 `compute_metrics(result, model, duration_ms)`**가 뽑는다 — DB 기록(`runlog.py`)과 분리해, **`execute`가 DB 모듈을 거치지 않는 seam 순수성**을 유지(A3 확정). Input 노드 출력은 `None`이라 `deps.upstream`에서 자동 제외되고, Output 노드는 상류 Agent 출력을 `{label: output}`으로 집계해 `final_result`로 반환한다.

**상태 매핑** (MVP는 굵은 3개만, 토큰/툴은 SSE 단계):

| 시점 / Pydantic AI 이벤트                              | UI 상태                                |
| ------------------------------------------------------ | -------------------------------------- |
| 노드 시작                                              | **`node_status: running`** (=thinking) |
| 노드 종료                                              | **`node_status: done`** (+ 최종 출력)  |
| 예외                                                   | **`error`**                            |
| (SSE) `PartDeltaEvent` + `TextPartDelta.content_delta` | `token` (=타이핑)                      |
| (SSE) `FunctionToolCallEvent`                          | `tool` (=calling-tool)                 |

**실행 배관 (폴링 ↔ executor)** — MVP는 SSE보다 훨씬 단순(큐·sentinel 없음):

- `/api/runs/start` 핸들러가 Run 1행을 만들고 executor를 **백그라운드 task로 시작**(`asyncio.create_task`), 곧바로 `{run_id}`를 반환한다. (주의: task 핸들을 모듈 레벨 **`dict[run_id, Task]`**에 보관 — GC로 회수되지 않게 하면서 `cancel`이 run_id로 그 task를 찾게 한다(`set`이면 못 찾음). `add_done_callback`으로 완료 시 제거 + 예외 회수. A4 확정.)
  executor의 `emit`은 **LogEvent 1행 기록**(짧은 DB 세션).
- 프론트는 `/api/runs/{id}`를 **~1초마다 폴링**해 노드별 최신 상태/출력을 받아 `updateNodeData`로 그 노드만 갱신한다. `status`가 `done`/`error`면 폴링 종료. **증분 폴링(A4 확정)**: 응답의 `cursor`(=받은 이벤트 중 최대 `seq`)를 다음 호출에 `?since=cursor`로 넘기면 **그 이후 바뀐 노드만** 돌아온다 → 노드가 많아도 매 폴링이 run 전체 이벤트를 다시 읽지 않는다. `since` 생략 시 전체 상태(첫 폴링·`curl`·하위호환).
- **DB 세션은 "쓸 때마다 짧게"**: emit·폴링 모두 잠깐 열고 닫는다(SQLModel 동기 세션 장시간 점유 시 SQLite 락 위험). 동기 DB 작업이 길면 `run_in_threadpool`로 감싼다. 한 run 안에서도 **백그라운드 task(쓰기)와 폴링(읽기)이 같은 `dev.db`에 동시 접근**하므로, 시작 시 **WAL 모드**(`PRAGMA journal_mode=WAL`)를 켜 읽기·쓰기가 서로 막지 않게 한다 → `database is locked` 예방(db.py에서 1회). 단 **WAL도 쓰기는 한 번에 하나**라(읽기↔쓰기만 풀어줌) 동시 run이 생기면 쓰기는 직렬화된다 → `PRAGMA busy_timeout`도 함께 켜 짧은 경합은 자동 재시도. (동시성이 더 커지면 §13처럼 Postgres로.) **PRAGMA 적용 위치(A1 구현)**: WAL은 DB 파일에 박히는 영속 설정이라 `init_db`에서 **1회**, `busy_timeout`·`foreign_keys`는 **연결마다 리셋**되므로 `@event.listens_for(engine, "connect")` 리스너에서 새 연결마다 건다(§5 FK 강제도 이 리스너의 `PRAGMA foreign_keys=ON` 덕분).
- **실패 마감(A4 확정)**: 마감(`status`/`error`/`final_result`/`finished_at`)은 분기에서 "무엇으로 마감할지"만 정하고 **맨 끝 한 곳에서 `asyncio.shield`로 1번만** 쓴다 — 취소가 마감 도중 끼어들어도 Run이 `running`에 영구히 남지 않게. 예외면 `status="error"`+`error`+**부분 결과**(`e.partial_outputs` → `final_result={"partial": ..., "failed_node": ...}`), 정상이면 `status="done"`+`final_result`. **취소(`task.cancel()`)도** 같은 식으로 마감하고, executor가 그 노드에 error 이벤트를 (shield로) 남겨 폴링에서 `running`으로 안 남게 한다.
- **(나중에) SSE 타이핑 효과**: 토큰을 한 글자씩 흘리고 싶어지면 `emit`만 `asyncio.Queue`+`StreamingResponse`로 바꾼다 — executor 본체·LogEvent·UI 계약은 그대로.
  큐·sentinel·끊김 처리 등 자세한 배관은 SSE 단계에서 별도 설계한다(현재 문서엔 미포함).

**agent_factory 핵심 규칙**:

- 모델 문자열 **핀 고정**: bare `openai:` 금지(deprecated, v2에서 동작 변경) → `openai-chat:` / `openai-responses:` 사용. Anthropic은 `anthropic:claude-...`. **build_agent는 `Agent(..., defer_model_check=True)`로 빌드** → 빌드 시점에 API 키를 요구하지 않아 키 없이 단위 검증(`TestModel`/`agent.override`, §12)이 가능. 잘못된 모델 문자열은 실제 `run` 때 명확한 에러로 드러난다. (A2 확정)
- 동적 출력: 우 패널의 JSON 스키마로 `StructuredDict(json_schema, name, description)` 빌드 — Pydantic AI가 **검증하지 않음** → **같은 스키마로 `@agent.output_validator`를 만들어 `jsonschema`로 검증**(실패 시 `ModelRetry`로 재시도). 결과는 방어적으로 읽기. **A2에서 확정한 세부**:
  - 검사기는 빌드 시점에 `jsonschema.Draft202012Validator(schema)`로 **1번만 컴파일**해 validator가 재사용 → 재시도마다 재파싱하는 낭비 제거.
  - validator는 **`jsonschema.ValidationError`만 잡아** `ModelRetry`로 보낸다. 스키마 자체가 잘못된 경우의 `SchemaError`는 **설정 버그**이므로 잡지 않고 그대로 터뜨려 무한 재시도를 막는다.
  - build_agent가 **빌드 시점에 스키마를 검증**(`type=="object"` + `Draft202012Validator.check_schema`)하고 잘못되면 명확한 `ValueError`를 던진다 → **A3 executor는 `build_agent(node.data)` 호출을 try/except로 감싸 그 노드만 `error`로** 만들어 그래프 전체가 죽지 않게 한다.
  - `StructuredDict`의 `description`엔 노드 systemPrompt(역할)를 넘겨 모델/로그가 노드를 식별하게 돕는다. 단 `name`은 **제공자(OpenAI/Anthropic) 툴 이름 charset 제약**(`^[a-zA-Z0-9_-]+$`)이 있어 label(공백·한글 가능)을 그대로 쓰지 않고 안전한 상수로 둔다.
- **데이터는 deps 한 통로로**: 질문지/답변+**상류 출력**을 `NodeDeps`에 담아 하나의 `@agent.system_prompt(ctx)`로 주입(프롬프트 문자열에 박지 않음). 역할(task)=우 패널 systemPrompt, 데이터(context)=deps로 분리 → 아래 코드. 타입드 와이어링(출력↔입력 스키마 강제 일치)은 의도적으로 로드맵(§11)으로 미룬다 — MVP는 텍스트 주입으로 충분.
- **질문별 범위 좁히기(questionId)**: 노드 설정의 `questionId`를 build_agent에서 캡처해 `inject_context`가 그 질문만 주입(없으면 전체). deps는 갈래마다 새로 안 만들고 **주입 시점에 필터** → 갈래 파이프(§4)에서 "질문k 에이전트가 질문k만 보기"가 노드 설정 한 줄로 해결.
- 확장 지점: 새 역할은 **노드 타입 추가가 아니라 기존 Agent 노드의 프롬프트·출력 스키마 설정**으로 끝난다. 진짜 새 노드 타입(예: Tool 노드)만 `agent_factory` 분기를 늘린다.

```python
# 데이터 주입 — 질문지/답변/상류출력을 deps 한 통로로 (역할=프롬프트, 데이터=deps)
@dataclass
class NodeDeps:
    questionnaire: list[dict]      # [{id, question}] — 정규 계약. (UI 패널은 {questionId, questionText}로
                                   #   적으므로(§4) A3 executor의 build_deps seam이 여기서 1번 정규화한다.
                                   #   inject_context도 두 표기를 모두 받는 헬퍼(question_id_of/question_text_of)를 쓴다.)
    answers: dict[str, str]        # {questionId: answer}
    upstream: dict[str, dict | str]  # {nodeLabel: 그 노드의 출력} — 직속 상류. 스키마 출력은 dict,
                                   #   스키마 없는 텍스트 출력(output_type=str)은 str (A3 확정: dict만 받으면 텍스트 출력이 조용히 소실됨)

question_id = node.data.get("questionId")           # build_agent가 노드 설정에서 캡처(없으면 None=전체)

@agent.system_prompt                                # 데이터(동적): 자동 주입
def inject_context(ctx: RunContext[NodeDeps]) -> str:
    d = ctx.deps
    questions = d.questionnaire
    if question_id:                                 # questionId 있으면 그 질문 하나만
        questions = [q for q in questions if q["id"] == question_id]
    lines = ["[질문지와 답변]"]
    for q in questions:
        lines.append(f"- {q['question']}\n  답변: {d.answers.get(q['id'], '(미응답)')}")
    if d.upstream:                                  # 앞 노드가 있으면(fan-in이면 여러 개)
        lines.append("\n[이전 단계 결과]")
        for label, out in d.upstream.items():
            lines.append(f"- {label}: {json.dumps(out, ensure_ascii=False)}")
    return "\n".join(lines)
# 역할(정적): 우 패널 systemPrompt 는 Agent(system_prompt=...) 로 따로 → 사용자 프롬프트엔 "무엇을 하라"만
```

---

## 8. 상태/이벤트 계약 (한 곳에서 정의, 어디서나 재사용)

> **상수로 중앙화(A3 확정)**: event 종류(`EVENT_NODE_STATUS`/`EVENT_DONE`/`EVENT_ERROR`)와 status 값(`STATUS_RUNNING`/`STATUS_DONE`/`STATUS_ERROR`)은 **`models.py`에 상수로 정의**한다. 생산자(executor)·소비자(runlog·테스트·향후 폴링)는 **문자열 리터럴 대신 이 상수를 import**해 오타로 인한 조용한 불일치를 막는다.

**이벤트 1개 = LogEvent 행** (같은 모양 → 폴링·재생·향후 SSE가 같은 렌더러를 공유):

```json
{
  "event": "node_status|tool|done|error",
  "node": "<id>",
  "seq": 12,
  "...": "data"
}
```

- **서버(MVP/폴링)**: `/runs/{id}`는 노드별 최신 상태/출력을 JSON으로 반환. `json.dumps(..., ensure_ascii=False)`로 한글(재질문) 가독성 유지.
- **클라이언트(MVP/폴링)**: `axios`로 `/runs/{id}`를 ~1초마다 GET → 노드별 `updateNodeData`. `status`가 `done`/`error`면 멈춤.
- **(SSE 단계)**: 서버는 `StreamingResponse(media_type="text/event-stream")` + `Cache-Control: no-cache`·`X-Accel-Buffering: no`(nginx 버퍼링 방지), `data:`는 한 줄. 클라는 `@microsoft/fetch-event-source`(POST 스트림 수신). 토큰 델타는 저장하지 않고 노드 종료 시 최종 텍스트 1행만 저장.
- **끊김 처리**: 폴링은 지속 연결이 없어 끊김 문제가 거의 없다(다음 폴링에 자동 복구). SSE 단계의 `sse-starlette` keep-alive/끊김 감지는 Phase 4.

**프론트 함정 체크리스트** (조사 기반, 입문자 필독):

- 패키지는 `@xyflow/react` (구 `reactflow` 아님). `import '@xyflow/react/dist/style.css'` 필수(없으면 노드가 안 보임).
- `nodeTypes`는 **모듈 스코프 상수**(컴포넌트 안에서 만들면 무한 리렌더).
- `useReactFlow`/`useNodes` 등 훅 쓰는 컴포넌트는 전부 `<ReactFlowProvider>` 안에.
- `node.data` 직접 변경 금지(항상 새 객체). 드롭 위치는 `screenToFlowPosition` 사용.
- 폴링 응답마다 전체 `setNodes` 금지 → 변한 노드만 `updateNodeData(nodeId, …)`로 리렌더.

---

## 9. 의존성 (최소, 버전 핀)

> 버전은 **공식 레지스트리(npm/PyPI) 최신 안정판(2026-06-06 확인)** 기준. 범위 핀(semver)으로 패치는 받되 **메이저 변경은 막는다**.
> 특히 `pydantic-ai`는 v2에서 동작이 바뀌므로(예: bare `openai:` 기본값 변경, §7) `<2`로 상한을 둔다.

- **backend** (`pyproject.toml`):
  - `fastapi>=0.136,<1`
  - `uvicorn>=0.49,<1`
  - `pydantic-ai-slim[openai,anthropic]>=1.106,<2`
  - `sqlmodel>=0.0.38,<0.1`
  - `python-dotenv>=1.2,<2`
  - `jsonschema>=4.26,<5` — 출력 스키마 검증(§4·§7)
  - (dev) `pytest>=8,<9` — `[project.optional-dependencies] dev`로 분리(`pip install -e ".[dev]"`). 단위 검증용(§12, A2부터).
  - `.env`에서 `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` 로드(rpa 서비스와 동일 방식).
- **frontend** (`package.json`):
  - `react@^19.2.7`, `react-dom@^19.2.7`
  - `@xyflow/react@^12.11.0`
  - `axios@^1.17.0` — 폴링/CRUD에 사용
  - `@microsoft/fetch-event-source@^2.0.1` — **SSE 타이핑 단계에서만** 추가(MVP 폴링엔 불필요)
  - `react-router-dom@^7.17.0`
  - `tailwindcss@^4.3.0` + `@tailwindcss/vite@^4.3.0` — **Tailwind v4 (공식 Vite 설치)**: `vite.config.ts`에 `tailwindcss()` 플러그인 추가 + `index.css`에 `@import "tailwindcss";` 한 줄. **`tailwind.config.js` 없음** — 테마는 CSS `@theme { --color-…: … }`로 정의. shadcn도 v4 + `@tailwindcss/vite` 사용(`npx shadcn@latest init` → `add`).
  - (dev) `vite@^8.0.16`, `typescript@^6.0.3`
  - **zustand는 v1에 넣지 않음**(선형 파이프라인에는 `updateNodeData`로 충분).

---

## 10. 구현 순서 (MVP → 로드맵)

### MVP — 가장 작은 end-to-end

> **원칙: 백엔드 수직 슬라이스 먼저.** UI를 한 줄도 짓기 전에 "재질문이 잘 나오는가?"를 먼저 검증한다 →
> 가치가 가장 일찍 확인되고, 막혀도 범위가 좁아 디버깅이 쉽다. (**A**: 백엔드만으로 end-to-end → **B**: 그 위에 에디터)

**A. 백엔드 수직 슬라이스 (UI 없음 — 여기서 가치 검증 끝)**

1. **백엔드 뼈대**: FastAPI + SQLModel 3테이블 + SQLite `dev.db` 시작 시 자동 생성(+`PRAGMA journal_mode=WAL`). `.env` 로드.
2. **agent_factory 단위 확인**: 손으로 쓴 `node.data` dict 1개 → `build_agent` → `run_sync`로 **재질문 dict가 나오는지** 확인(`{missing_info, followup_questions}`, output*validator 통과). ← *가장 먼저 오는 가치 검증\_ (API 키 없이 `TestModel`로도 가능, §12)
3. **Executor v1**: 위상정렬 → 범용 Agent가 UI 출력 스키마(StructuredDict + **output_validator(jsonschema)**)로 **1회 실행**(`agent.run()`) → deps로 질문지/답변+상류 출력 주입(§4·§7) → 시작·종료에 노드 상태(running/done)와 **종료 시 요약 지표(토큰·비용·소요시간·재시도, §5)**를 LogEvent로 기록(run 합계는 Run에 적재). 하드코딩한 graph(`Input→Agent→Output`) dict로 **end-to-end 실행**을 테스트/CLI로 확인.
4. **API + 폴링**: `/api/runs/start`가 백그라운드 실행 시작 + `run_id` 반환 → `/api/runs/{id}`를 `curl`로 폴링해 노드 running→done과 `final_result` 저장 확인. → **여기까지가 수직 슬라이스: UI 없이 재질문이 DB에 저장되고 폴링으로 읽힌다.**

**B. 그 위에 에디터 얹기 (백엔드는 이미 검증됨)**

5. **에디터 3열**: `<ReactFlowProvider>` 안에 좌 팔레트(Input / Agent / Output) + 중 캔버스(Background+Controls) + 우 속성 패널. 우 패널에서 model/systemPrompt/outputSchema(JSON) 편집.
6. **저장/로드**: PUT/GET `/api/pipelines`로 `toObject()` JSON 저장·복원.
7. **프론트 폴링 연결**: 실행 시 `/runs/{id}`를 ~1초 폴링해 **변한 노드만** `updateNodeData`로 running→done 표시.
8. **1차 목표 통합 검증**: 에디터에서 직접 `Input → Agent(재질문 생성) → Output`을 만들고 얇은 답변 투입 → 노드 상태(running→done) 관찰 → 빈틈에 대한 **재질문 목록**이 생성되고 출력 스키마 검증을 통과하는지 확인(§12).

### 이후 로드맵

- **다음 우선 — 실시간 타이핑(SSE)**: 폴링을 **SSE 토큰 스트리밍**으로 업그레이드해 ChatGPT식 타이핑 효과 추가. MVP 계약 그대로, `emit`만 큐+`StreamingResponse`로 교체. 자세한 배관(큐·sentinel)은 그 단계에서 설계한다.
- **Phase 1** — shadcn 사이드바 + Pipes data-table(목록/생성/수정/검색/필터/페이지네이션). 다중 Agent(질문항목별) 체이닝, Output이 전체 재질문 집계.
- **Phase 2** — Logs 페이지(폴링 라이브 + `seq` 재생, 동일 렌더러). **run별 비용·소요시간·재시도(§5 요약 지표)를 표로 노출** → 로그·비용 관리를 자체 사이트에서 완결.
- **Phase 3** — 시뮬레이션 플레이그라운드(저장 없이 현재 그래프 실행). (선택) 자주 쓰는 프롬프트·스키마를 우 패널 "예시 채우기" 버튼으로 제공. **비개발자(법무팀) 친화 — 출력 스키마를 날 JSON 대신 폼(form)으로 입력하는 빌더**: 필드명·타입·필수여부를 클릭으로 추가하면 내부에서 JSON 스키마로 변환(검증·재시도 로직은 그대로). "법무팀이 직접 설계·수정"이 핵심 목표(§1·§11)이므로, 실제 비개발자 온보딩 시점에 우선순위를 끌어올린다.
- **Phase 4** — 견고성: `sse-starlette`(끊김 감지/keep-alive), error 상태 노출, 노드 retries, **노드별 타임아웃·토큰 상한(폭주/비용 방지)**, 연결 검증(self-loop 금지) `isValidConnection`. ⚠️ **incoming 1개 강제 금지** — 통합/집계 에이전트는 fan-in(여러 incoming)이 정상이므로 이 제약을 두면 안 된다(§4 갈래 파이프).
- **Phase 5** — Tool(함수) 노드(`Tool.from_schema`) + `agent.iter()`로 툴 호출 가시화. (필요 시) **사람이 답하는 진짜 인터랙티브 재질문 루프** = pause/resume 도입.
- **Phase 6** — (정말 필요할 때만) 진짜 병렬 fan-out/fan-in 또는 durable resume → `execute()` 내부만 pydantic-graph로 교체. UI·SSE·로그 계약 불변. 검증 결과로 **자동 재생성하는 루프(되돌아가는 엣지)**가 필요해지면 같은 자리에서 반복 인터프리터로 교체.

---

## 11. 가정 및 주의사항

- **단일 사용자·인증 없음**(MVP). 다중 사용자 필요 시 `User` 테이블 + Pipeline에 `owner_id` 추가(나중에 쉬움).
- **SQLite**로 시작. 회사 표준 DB(Java/Spring)와 정렬이 필요해지면 SQLModel로 Postgres 전환이 용이.
- **프론트엔드는 신규 별도 앱**: vwsFront에 통합하지 않고 `agent-system/frontend/`에 **처음부터 최신 스택으로 깔끔하게** 새로 구성한다(Vite+React+TS+@xyflow/react+shadcn). vwsFront와는 코드 공유가 아니라 **같은 도구·관례**만 따른다.
- **모델 id**: Anthropic은 `claude-opus-4-8` / `claude-sonnet-4-6` / `claude-haiku-4-5`로 확정.
  OpenAI는 보유 권한에 맞는 정확한 모델 id를 `.env`/드롭다운에서 `openai-chat:` 접두사로 지정.
- **출력 스키마(타입드 출력)**: 기본 출력 예(재질문 생성 `{missing_info, followup_questions[]}`, 검토 `{is_sufficient, notes}`)가
  충분한지, 법무팀이 더 풍부한 필드(예: 누락된 청구원인 요소)를 원하는지는 추후 조정 가능 — **우 패널 JSON 스키마만 바꾸면** 검증까지 자동으로 따라간다.
  다만 비개발자가 **날 JSON을 직접 편집**하는 건 어렵다(중괄호 하나만 틀려도 막힘) → MVP는 JSON 유지(개발자가 먼저 검증), 실제 비개발자 사용 단계에서 **폼(form) 기반 스키마 빌더**(Phase 3)로 대체.
- **입력 타입**: 노드의 "입력"은 deps + 상류 출력이다. Pydantic AI `deps_type`은 **정적 타입체크용**(런타임 검증 아님). 노드 간
  출력↔입력 스키마 일치를 강제 검증하는 "타입드 와이어링"은 로드맵(필요 시 `isValidConnection` + 스키마 호환 체크).
- **그래프 사전 검증(MVP)**: 실행 직전 `validate_graph`로 **Input 1개·Output 1개·빈 그래프 아님·Agent label 고유**를 확인(§7). self-loop 금지 같은 정교한 연결 검증은 Phase 4. **fan-out/fan-in(갈래·합치기)은 정상 DAG라 그대로 허용** — incoming 개수를 1개로 제한하지 않는다.
- **갈래 파이프 실행 비용(순차)**: MVP는 노드를 하나씩 순차 실행한다. 질문 N개로 갈래를 펼치면 LLM 호출이 `약 2N+1`번 줄줄이 이어져 **느려질 수 있다**(폴링으로 진행상황은 보임). 동시 실행(병렬)은 Phase 6. → **MVP 데모는 N을 1~2개로 작게** 시작해 "고장난 듯 느림"을 피한다.
- **비용·폭주 방지**: LLM 호출의 **타임아웃·최대 토큰 상한**은 MVP엔 없고 Phase 4로 미룸. 내부 도구라 즉각 위험은 낮지만, 긴 체인은 비용이 누적될 수 있음.
- **프로덕션 재사용**: 저장된 파이프라인을 서비스가 고객 답변마다 자동 실행하는 운영 경로(큐 + 크론 워커, 버전 스냅샷)는 **§13**에 별도 정의. 같은 `execute()` seam을 재사용하므로 MVP를 다시 안 짜도 됨.

### MVP 운영 전제 (코딩 시작 전 반드시 갖출 것)

설계는 견고하나, 아래는 "그림대로 end-to-end 실행"의 전제다(미루면 첫 실행부터 막힌다).

- **CORS (차단 요소)**: 프론트(:5173)와 백엔드(:8000)는 **다른 출처**라, FastAPI에 `CORSMiddleware`로 프론트 출처를 허용하지 않으면 axios 폴링·CRUD가 전부 막힌다 → `main.py`에서 1회 설정(새 의존성 없음). 허용 출처는 기본 `http://localhost:5173`이며, 배포·팀원 환경이 다르면 `.env`의 `FRONTEND_ORIGIN`으로 덮어쓴다(A1 구현). *주의: `load_dotenv()`는 `add_middleware`보다 먼저(모듈 최상단) 호출해야 .env 값이 반영된다.*
- **실행 취소·타임아웃 (비용 안전핀)**: 폭주·정지한 run을 멈출 수단을 MVP에 둔다 — (a) **타임아웃(A4 확정)**: Agent 호출 1회를 `async with asyncio.timeout(N)`으로 감싸 **노드 전체(재시도·검증·HTTP 호출 포함)의 wall-clock 상한**을 건다. 초과 시 취소가 전파돼 진행 중 HTTP 요청까지 끊고 `TimeoutError`로 그 노드를 error 마감. (pydantic-ai 네이티브 per-request `model_settings.timeout`은 asyncio 취소가 이미 HTTP를 끊으므로 **중복이라 쓰지 않는다**.) 값은 `.env`의 `RUN_TIMEOUT_SECONDS`(기본 120, SDK 기본 600초보다 짧게)로 덮어쓰며, `'0'`·음수·숫자 아님은 기본값으로 안전 폴백. (b) `POST /api/runs/{id}/cancel`로 백그라운드 task를 `task.cancel()`. 토큰 상한 등 정교한 가드는 Phase 4지만, 이 둘은 MVP에 포함한다.
- **고아(orphan) task 정리**: 탭을 닫아도 백그라운드 run은 끝까지 돈다(종단 DAG라 비용은 유한). 서버 시작 시 오래된 `running` Run을 `error`로 마감하는 간단한 리퍼(reaper)나 위 cancel로 충분.
- **마이그레이션**: `create_all()`은 **기존 테이블에 컬럼을 추가하지 못한다**(없는 테이블만 생성). §5 스키마가 바뀌거나 §13 컬럼을 더할 땐 **Alembic** 마이그레이션이 필요 — "DB 전환 쉬움"(이 절)의 숨은 전제.
- **관측성(observability)**: **1차 수단은 자체 LogsPage**다 — 노드별 상태·출력에 더해 토큰·비용·소요시간·재시도(요약 지표 §5)를 **내 사이트에서** 본다(외부 서비스 0). 더 깊은 트레이스(중첩 span·HTTP 레벨)가 필요할 때만 **선택적으로** Pydantic AI의 Logfire/OTel을 개발 단계에 켠다(표준 OTel이라 self-host도 가능). 실제 PII가 흐르면 `include_content=False` 또는 self-host.
- **(MVP 범위 밖) 법률 PII 거버넌스**: 답변은 민감정보지만 **MVP에서는 다루지 않는다**(평문 저장·로깅·제3자 LLM 전송 그대로 둔다). 보존·마스킹·암호화·DPA는 운영 전환(§13) 단계에서 별도 검토 — 의식적 제외이지 누락이 아니다.

---

## 12. 검증 방법 (end-to-end)

1. **백엔드 기동**: `cd agent-system/backend && uvicorn app.main:app --reload`. `http://localhost:8000/docs`에서 라우트 확인, 시작 시 `dev.db` 생성 확인.
2. **단위 확인**: `agent_factory.build_agent`에 샘플 `node.data`를 주고 `run_sync`로 재질문 dict가 나오는지(키 채워짐 + output_validator 통과) 먼저 확인.
3. **프론트 기동**: `cd agent-system/frontend && npm run dev`. 캔버스에 노드가 보이는지(=CSS import OK), 팔레트 드롭/연결/우패널 편집 동작 확인.
4. **저장/로드**: 파이프라인 저장 후 새로고침 → 그대로 복원되는지(`/api/pipelines/{id}`).
5. **실행(폴링)**: 얇은 답변으로 Run → ~1초 폴링으로 노드가 running→done으로 바뀌고, 출력이 스키마 검증을 통과하는지, `final_result`가 합리적 재질문 목록인지 확인.
6. **로그 재생**: 같은 run을 `/api/runs/{id}/logs`로 다시 열어 라이브와 동일하게 재생되는지 확인.

> API 키 없이 먼저 검증하려면 `agent_factory`에 테스트용 더미 모델(`pydantic_ai.models.test.TestModel`)을 끼워
> 폴링/위상정렬/저장 경로부터 검증하는 것을 권장.
> 단 `TestModel`은 **정상 더미만 반환**하므로 output_validator 실패→`ModelRetry` 재시도 경로(이 시스템의 안전망)는 못 돌린다 → 그 경로는 일부러 잘못된 출력을 내는 `FunctionModel`로 따로 검증한다.

---

## 13. 프로덕션 재사용 경로 (큐 + 크론 워커)

> MVP(§1~§12)는 **사람이 캔버스에서 만들고 지켜보는** 도구다. 이 장은 그 파이프라인을 **회사 서비스가 고객 답변마다 자동으로 재사용**하는 운영 경로를 정의한다.
> 핵심: **에디터(사람)와 워커(서비스)는 같은 `execute()` seam을 공유**한다 — 재작성 없이 입구만 하나 더 다는 것.

### 그림 — fire-and-forget 큐

```
[회사 서비스]                         [agent-system]
고객 답변 제출
   │ ① enqueue(파이프라인 + 답변)
   ▼
Run(status="pending")  ◀── 실행 시점 graph 스냅샷 박제(아래 모델 델타)
   │
   ▼ ② 크론 워커가 주기적으로 pending 조회 → claim
worker: execute(graph_snapshot, answers, emit→DB)
   │
   ▼ ③ 결과 저장: Run.final_result=재질문 목록, status="done"
   │
   ▼ ④ 서비스가 Run 결과를 읽어 고객에게 재질문 전달
```

### 핵심 설계 4가지

1. **큐 = `Run` 테이블 재사용** — 새 인프라·개념 0. "대기 중인 작업"은 곧 `status="pending"`인 Run 1행이다. enqueue = Run 생성, 워커 = pending Run 처리.
2. **버전 스냅샷(가장 중요)** — enqueue 시 그 순간의 graph를 Run에 **박제**한다. 그래야 ① 나중에 누가 파이프라인을 수정/삭제해도 **이미 큐에 든 작업·과거 실행이 안 흔들리고**, ② "이 고객의 재질문은 정확히 어떤 로직으로 나왔나"를 **재현·감사**할 수 있다(법무 도메인 필수). enqueue와 실행 사이 시간차가 큰 큐 구조에선 더더욱 필수.
3. **크론 워커** — `/runs/start`(사람용 in-process task) 대신, **별도 프로세스**(`python -m app.worker`)가 cron으로 주기 기동해 `pending`을 모아 처리한다. 같은 작업을 두 워커가 잡지 않도록 **원자적 claim**(pending→running 전환)이 필요: 단일 워커면 단순, 다중 워커면 Postgres `SELECT … FOR UPDATE SKIP LOCKED`.
4. **UI 불필요** — 이 경로는 fire-and-forget. 폴링/캔버스는 **사람이 설계·테스트할 때만** 쓰고, 서비스는 결과(`Run.final_result`)만 읽는다.

### `Run` 모델 델타 (프로덕션에서만 추가, MVP §5엔 불필요)

```python
status: str            # ... | "pending"   ← 큐 대기 상태 추가
graph_snapshot: dict = Field(sa_column=Column(JSON))  # enqueue 시점 graph 박제(버전 고정·감사)
attempts: int = 0      # (다중 워커/재시도 시) claim·재시도 횟수
```

### 운영 전환 체크리스트

- **DB**: 단일 워커 + 저volume이면 SQLite로 충분. 다중 워커/동시성이 생기면 **Postgres**(+ `SKIP LOCKED`)로 — SQLModel이라 전환 쉬움(§11).
- **인증**: 서비스→agent-system 호출에 **내부 API 키**. 에디터(사람)와 워커(서비스) 경로 분리.
- **비용·폭주**: 노드별 **타임아웃·토큰 상한**(Phase 4)을 켠다 — 고객 트래픽이 곧 비용.
- **실패/재시도**: 실패 Run은 `error`로 남기고 필요 시 `attempts`로 재시도. 부분 결과(`final_result.partial`, §7)로 어디서 멈췄는지 추적.
- **모니터링**: pending 적체·error 비율 상승 시 알림.

> **변경 불변식**: 이 경로를 추가해도 `execute()`·노드·출력 스키마·LogEvent 계약은 그대로다. 바뀌는 건 **입구(누가 enqueue/실행하나)** 와 **저장 필드 몇 개**뿐.

---

## 부록 A. 참고 자료

- Pydantic AI: https://ai.pydantic.dev/ (Agent, `run_stream_events`, `StructuredDict`, `Tool.from_schema`, `output_validator`, deps)
- pydantic-graph: https://ai.pydantic.dev/graph/ (미사용. 향후 `execute()` 교체용으로만 검토)
- React Flow v12: https://reactflow.dev/ (custom nodes, drag&drop, `updateNodeData`, `toObject`)
- FastAPI SSE: `StreamingResponse(media_type="text/event-stream")`, `sse-starlette`
- SQLModel: https://sqlmodel.tiangolo.com/ (JSON 컬럼 = `Field(sa_column=Column(JSON))`)
- jsonschema: https://python-jsonschema.readthedocs.io/ (`validate(data, schema)` — 출력 검증, §4·§7)

---

## 부록 B. 용어 설명 (입문자용)

> 본문에 나오는 낯선 용어를 한 줄로 풀이. SSE↔DB 배관은 SSE 단계에서 별도 설계한다(현재 미포함).

| 용어                          | 한 줄 설명                                                                                                            |
| ----------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| **DAG**(방향성 비순환 그래프) | 화살표가 한 방향이고 되돌아오는 고리가 없는 그래프. 우리 파이프라인의 모양.                                           |
| **위상정렬 / Kahn**           | 화살표 순서를 어기지 않게 노드를 일렬로 줄 세우는 것. Kahn은 그 대표 알고리즘.                                        |
| **seam(이음새)**              | 나중에 통째로 갈아끼우려고 만든 "교체 지점". 여기선 `execute()` 함수.                                                 |
| **deps / `deps_type`**        | Agent에 넘기는 **의존성**(질문지·답변 등). `deps_type`은 그 타입을 정적으로 표시(런타임 검증 X).                      |
| **StructuredDict**            | JSON 스키마를 붙인 dict 출력 타입. 모델에 형태를 알려주지만 **스스로 검증은 안 함**.                                  |
| **output_validator**          | Agent 출력이 올바른지 검사하는 함수(데코레이터). 우리는 여기서 `jsonschema`로 검사.                                   |
| **ModelRetry**                | 검증 실패 시 "다시 해줘"라고 모델에 재시도를 요청하는 예외.                                                           |
| **jsonschema**                | JSON이 스키마에 맞는지 검사하는 표준 파이썬 패키지.                                                                   |
| **SSE**(Server-Sent Events)   | 서버→브라우저 **한 방향** 실시간 푸시 기술. (MVP는 미사용 — 나중 타이핑 단계)                                         |
| **폴링(polling)**             | 클라이언트가 일정 간격(예 1초)으로 "다 됐어요?"를 GET으로 물어보는 방식. SSE의 더 단순한 대안. **MVP의 실시간 방법.** |
| **`asyncio.Queue`**           | 비동기 환경의 줄(컨베이어 벨트). 한쪽이 넣고 한쪽이 꺼냄.                                                             |
| **백그라운드 task**           | 응답과 별개로 도는 비동기 작업(`asyncio.create_task`).                                                                |
| **sentinel(종료 표식)**       | 큐에 더 올 게 없음을 알리는 특별한 값(예: `None`).                                                                    |
| **`run_in_threadpool`**       | 동기(블로킹) 함수를 비동기 흐름에서 안전하게 돌리는 래퍼(별도 스레드).                                                |
| **StreamingResponse**         | 응답을 조금씩 흘려보내는 FastAPI 응답(SSE에 사용).                                                                    |
| **async / await**             | 기다리는 동안 멈추지 않고 양보하는 비동기 함수 문법.                                                                  |
| **discriminated union**       | `type` 필드로 종류를 구분하는 타입 묶음. 노드 `data` 타입 정의에 사용.                                                |
| **nodeTypes**                 | React Flow에 "이 type은 이 컴포넌트로 그려라"를 알려주는 표. **모듈 스코프 상수**여야 함.                             |
| **updateNodeData**            | 특정 노드의 `data`만 바꿔 **그 노드만** 다시 그리게 하는 React Flow 함수.                                             |
| **toObject**                  | 캔버스 전체를 `{nodes, edges, viewport}` JSON으로 추출.                                                               |
| **screenToFlowPosition**      | 화면(픽셀) 좌표를 캔버스 좌표로 변환.                                                                                 |
| **semver 핀**(`^`, `<2`)      | 버전 범위 지정. `^`는 메이저 안에서 최신, `<2`는 메이저 2 미만으로 상한.                                              |
