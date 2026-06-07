# agent-system 아키텍처 설계서 (v2 — 범용 워크플로우 엔진)

> 마우스 드래그앤드롭으로 Pydantic AI 에이전트를 **컴포넌트처럼 조립·연결**해, 질문지뿐 아니라
> **어떤 업무든** LLM 워크플로우를 시각적으로 설계·실행·모니터링하는 웹 기반 노드 에디터.

| 항목      | 내용                                                                                                  |
| --------- | ----------------------------------------------------------------------------------------------------- |
| 문서 상태 | **v3 — 입력·출력 전부 "텍스트"로 단순화.** 백엔드 엔진 완성 + 프론트 에디터(Phase 7) 구현 중            |
| 작성일    | 2026-06-06 (v3 동기화: 2026-06-07 · Phase 6 도구 데모 반영: 2026-06-07)                                |
| 대상 독자 | 개발자 중심 — 입문자는 **부록 B 용어 설명**과 [비개발자용 문서](./Architecture_non_developers.md) 병행 |
| 1차 use case | 소장(訴狀) 질문지 **재질문(follow-up) 생성** — 범용 시스템 위의 **한 인스턴스**                    |
| 재설계 근거 | [Redesign-Proposal.md](./Redesign-Proposal.md)(v2 멀티 에이전트·적대적 검증) · [Simplification-Proposal.md](./Simplification-Proposal.md)(v3 텍스트 단순화) · 프론트는 [Frontend-Design.md](./Frontend-Design.md) |

> **v1 → v2 → v3 한 줄 요약**: (v2) 시스템이 "질문지(questionnaire/answers)"를 알던 것을 **"범용 입력(inputSchema/inputs)"** 만 알게 바꿨고 → (v3) 그 입력·출력마저 **전부 자유 텍스트(string)** 로 통일했다. 이제 입력은 **텍스트 박스 1개**(`{input: "..."}`)이고 Agent 출력은 **항상 순수 텍스트**다. "출력 스키마·입력 양식(칸)·입력 타입·`fieldId`" 개념을 전부 제거 — 비개발자(법무팀)가 쓰기 쉽게(이유는 [Simplification-Proposal.md](./Simplification-Proposal.md)). 실행 엔진(`execute()`)·로그·폴링 계약은 **그대로**(5가지 불변식 유지).

---

## 구현 현황 (이 문서를 코드와 맞추는 기준)

| Phase | 내용 | 상태 |
| --- | --- | --- |
| **0** | **deps 범용화** — 질문지 전용 deps → 범용 입력(v3에서 텍스트 한 덩어리로 더 단순화) | ✅ **완료** |
| **1** | ~~입력 계약 검증~~ — `schema_from_fields`/`validate_inputs`로 입력 타입·필수 → 422 | ⛔ **v3에서 제거** (입력이 자유 텍스트라 타입 검증이 불필요) |
| **v3** | **텍스트 단순화** — 입력·출력 전부 string, `inputSchema`·`outputSchema`·`fieldId`·입력 타입 제거 | ✅ **완료** ([Simplification-Proposal.md](./Simplification-Proposal.md)) |
| **2** | 라우터(조건 분기) — Router 노드 + `EXCLUDED` 값 전파 | ⬜ 계획 (§4·§7) |
| **3** | 서브플로우(조립·중첩) — Subflow 노드 + 실행 전 flatten | ⬜ 계획 (§4·§7) |
| **4** | 프로덕션(자동 실행) — 큐(Run 재사용) + 단일 워커 + graph 스냅샷 | ⬜ 계획 (§13) |
| **5** | 루프 — Loop 노드 + 경계 while + maxIterations | ⬜ 계획 (§4·§7) |
| **6** | 도구 — Agent에 tools attach (`data.tools` + TOOL_REGISTRY) | 🔵 **데모 구현** — 핵심 attach·검증·프론트 토글 동작(깡통 툴 2개) + **툴 호출 로그 노출**(이름·인자·반환). delegation usage 합산은 보류 (§4·§7) |
| **7** | 프론트 에디터 — 커스텀 노드 + 캔버스 + 속성 패널 + 실행 플레이그라운드 + 로그 화면 | 🔵 **구현 중** (MVP 도달 — §3·§8 / [Frontend-Design.md](./Frontend-Design.md)) |

> 본문에서 **✅ 구현됨 / 🔵 구현 중 / ⬜ 계획 / ⛔ 제거**를 명시합니다. 계획 항목은 "어떻게 얹힐지"까지 설계해 두되 코드엔 아직 없습니다.
> 개발 순서·체크리스트는 [TODO.md](./TODO.md), 프론트 상세는 [Frontend-Design.md](./Frontend-Design.md)에 있습니다.

> **v3 단순화 메모(Phase 0·1과의 관계)**: Phase 0는 "질문지 전용 → 범용 입력"으로 일반화했고, Phase 1은 그 범용 입력에 타입/필수 검증을 붙였다. v3는 **"어차피 LLM은 모든 걸 텍스트로 주고받는다"** 는 통찰로 한 걸음 더 갔다 — 입력을 **자유 텍스트 한 덩어리**로 통일해 입력 양식(칸)·타입 자체를 없애니, Phase 1의 입력 검증은 검증할 대상이 사라져 함께 제거됐다. 구조 검증(`validate_graph`)은 그대로다.

---

## 0. 한눈에 보기 (TL;DR)

- **프론트엔드**: React + Vite + TS + `@xyflow/react`(React Flow v12) + Tailwind/shadcn — 드래그앤드롭 캔버스. (🔵 Phase 7 구현 중 — 에디터·캔버스·노드 3종·속성 패널·실행 플레이그라운드·로그 화면까지 동작, §3·§8)
- **백엔드**: FastAPI + Pydantic AI + SQLite(SQLModel) — 노드를 런타임에 Agent로 만들어 실행. (✅)
- **실행 엔진**: 그래프 라이브러리 없이 **얇은 커스텀 실행기**(위상정렬 + 노드별 Agent 실행, ≈120줄). 단일 seam `execute(graph, inputs, emit, …)`. (✅)
- **입력은 텍스트 박스 1개**: Input 노드는 **설정이 없다**. 실행 시 자유 텍스트 한 덩어리(`{input: "..."}`)를 넣으면 deps로 하류에 노출. 라벨이 필요하면 텍스트 안에 직접 쓴다(예: `"사고 일시 → 작년쯤"`) → **질문지도 한 텍스트의 한 인스턴스**(§2·§4). (✅ v3)
- **범용 Agent 노드 1종**을 조립. 역할(추출/생성/검토)은 **프롬프트로만** 구분하고, **출력은 항상 순수 텍스트**(`output_type=str`) — 구조화 출력·검증·재시도 없음(§4). (✅ v3)
- **흐름**: `Input → Agent(들) → Output` 단방향 DAG. **갈래(fan-out)·합치기(fan-in) 지원**. MVP는 **순차 실행**(노드 하나씩). (✅)
- **조립·중첩·분기로 확장**: 파이프라인을 **컴포넌트처럼 다시 조립**(Subflow), **조건 분기**(Router), **경계 루프**(Loop)로 키운다 — 모두 아래 **5가지 불변식** 위에 *값·변환·핸들러*로만 얹힌다(§2). (⬜ 계획)
- **실시간**: **폴링**(브라우저가 ~1초마다 `/runs/{id}`를 GET). 타이핑 효과가 필요해지면 나중에 SSE로 업그레이드. (✅)
- **로그**: 모든 로그·비용을 **자체 로그 화면에서 관리**. DB엔 노드별 상태(running/done)·최종 출력 + **요약 지표(토큰·비용·소요시간·재시도)를 노드당 1행**으로 저장. (✅ 백엔드 / 🔵 로그 화면 Phase 7)
- **개발 원칙**: 모든 구현은 **공식문서를 확인한 뒤** 진행한다(추측 금지). **한 PR = 한 개념**(입문자 친화).

전체 데이터 흐름:

```
[브라우저]                                   [FastAPI 서버]
React + @xyflow/react 캔버스                  /api/pipelines    (CRUD ✅ soft delete)
  ├ 좌: 노드 팔레트(드래그)  POST graph+inputs  /api/runs/start   (구조검증→run_id 즉시 반환, 백그라운드 실행)
  ├ 중: 캔버스(노드 연결)   ─────────────────▶  /api/runs         (실행 이력 목록 ✅ RunSummary)
  └ 우: 속성 패널(노드 편집)  ◀──1초 폴링(GET)──  /api/runs/{id}    (노드별 상태/결과)
                                                  │               /api/runs/{id}/logs (재생 ⬜ 보류)
                                                  ▼
                          asyncio.create_task → executor.execute(graph, inputs, emit)
                            1) validate_graph(Input/Output 각 1개·Agent label 고유·model 필수) + topo_sort(Kahn)
                            2) build_deps: 실행 inputs["input"](자유 텍스트) → NodeDeps{input_text}
                            3) 노드 순회 → agent_factory가 Agent 생성(output_type=str) → agent.run() 1회
                            4) emit → 노드 상태(running/done/error)를 LogEvent 1행으로 기록
                                                  │
                                                  ▼
                                        SQLite (SQLModel): Pipeline / Run / LogEvent
                                        (프론트 폴링이 이 상태를 읽어 캔버스 갱신)
```

---

## 1. 배경 (왜 만드는가)

회사 서비스는 고객에게 **소장 작성을 위한 질문지**를 던지고 답변을 받는다. 답변이 불충분할 때
**재질문을 생성**해 빈틈을 메우는 판단을 지금은 사람이 매번 직접 한다. 이 판단을 **시각적으로 설계·실행**할 수
있게 하는 것이 첫 동기다.

하지만 **목표는 질문지에 머무르지 않는다.** 캔버스에 에이전트 노드를 놓고 선으로 연결해 **어떤 업무든**
워크플로우를 만들고, 만든 파이프라인을 **다시 컴포넌트로 조립**해 더 큰 워크플로우를 짓고, 외부 시스템이
그 워크플로우를 **자동 실행**하게 한다. 최종 목표는 **비개발자(법무팀)도 자유롭게 워크플로우를 만들고 편집**하는
것이다(기존 시스템과의 연결은 개발자가 담당, §4-도구·§13).

**1차 검증 use case** = 에디터에서 `입력(Input) → 범용 Agent(들) → 결과(Output)` 파이프라인을 만들고,
얇은 답변을 넣었을 때 부족한 부분에 대한 **재질문 목록**이 생성되는 것을 end-to-end로 확인. 이때 "질문지"는
**범용 입력의 한 인스턴스**일 뿐이다(§2).

**기존 환경과의 정합성** — Python(`rpa/` 서비스, OpenAI 호출)·프론트 Tailwind/shadcn(`vwsFront`)을 이미 사용 중.

---

## 2. 핵심 기술 결정과 근거

| 항목        | 결정                                                               | 이유                                                                                                                                                              |
| ----------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 실행 엔진   | **얇은 커스텀 실행기** (pydantic-graph 미사용)                     | UI가 내놓는 `{nodes, edges}` JSON을 그대로 1:1 소비. pydantic-graph 안정판은 엣지를 *파이썬 타입 주석*에 박는 구조라 데이터로 그래프를 조립하는 UI와 안 맞음(부록 C) |
| 입력 모델   | **자유 텍스트 한 덩어리 (`{input: "..."}`)**                      | 입력 양식(칸)·타입 개념을 제거. 라벨이 필요하면 텍스트 안에 직접 쓴다 → 질문지도 한 텍스트의 인스턴스. 외부 시스템도 같은 한 문자열로 호출(§4-1·§13). **v3의 핵심 변경**   |
| LLM 제공자  | **둘 다 — 노드별 드롭다운 선택**                                   | `anthropic:claude-...` / `openai-chat:...` 문자열만 바꾸면 됨                                                                                                       |
| 노드 모델   | **범용 Agent 노드 1종 (+ 계획된 Router/Subflow/Loop)**            | 역할은 **프롬프트로만** 구분. 새 노드 타입은 "진짜 새 실행 의미"가 있을 때만(Router/Subflow/Loop). Tool·Trigger는 노드가 아님(§4)                                      |
| 출력 타입   | **항상 순수 텍스트 (`output_type=str`)**                          | 모든 노드 출력이 string(pydantic-ai 기본값). 구조화 출력·`jsonschema` 검증·재시도 없음 — 노드 사이는 자연어로 흐른다. 구조가 꼭 필요한 곳(라우터·DB 저장)만 나중에 그 노드에만 다시 얹는다(§4·Simplification-Proposal §3-3) |
| 실시간 통신 | **폴링**(1초 GET) — MVP                                            | 노드 상태/결과만 보이면 충분. 배관 최소. 타이핑 효과가 필요하면 `emit`만 SSE로 교체                                                                                 |
| 저장소      | **SQLite + SQLModel**                                              | 클래스 1개 = 테이블. 그래프는 JSON 컬럼에 통째 저장(노드 종류 늘어도 스키마 불변)                                                                                   |
| 인증/사용자 | **MVP는 단일 내부 사용자, 인증 없음**                              | 내부 도구. 프로덕션 전환 시 내부 API 키(§13)                                                                                                                       |

### 🔑 5가지 불변식 (seam) — "절대 안 건드리는 것" 위에 얹기

v2의 모든 신기능(Router·Subflow·Loop·트리거·도구)은 **아래 5개 계약을 깨지 않고** 그 위에만 얹힌다. 이것이
"미니멀하고 안전하게 진화"하는 비결이며, 단계별 독립 PR이 서로 안 깨지는 근거다.

| # | 불변식 | 의미 |
| --- | --- | --- |
| ① | `execute(graph, inputs, emit, model_override, timeout)` 시그니처 | 사람(에디터)·서비스(워커)가 **같은 함수**를 공유(§7·§13) |
| ② | `emit(node_id, event, data)` 계약 | 로그·폴링·(나중에)SSE가 **같은 모양**을 공유(§8) |
| ③ | LogEvent 3테이블 (Pipeline/Run/LogEvent) | 노드 상태/결과의 **단일 진실원천**(§5) |
| ④ | 폴링 `GET /runs/{id}?since=` 계약 | 프론트가 의존하는 계약(§6) |
| ⑤ | `topo_sort`(Kahn)·`validate_graph` 순수 함수의 위상 의미 | 그래프 정렬의 의미(§7) |

**신기능을 얹는 3가지 방식 (이것만 씀):**

- **값 레벨(value-level)**: `EXCLUDED`라는 특별한 값을 하류로 흘려 가지치기 → **Router**(§7).
- **실행 전 변환(pre-execute transform)**: 실행 직전 그래프를 펼치기 → **Subflow**(§7 `flatten_graph`).
- **새 핸들러 한 개**: `run_node`에 분기(또는 `NODE_HANDLERS` 1줄) 추가 → **새 노드 타입**(§7).

> **확장 보험**: 실행 로직을 단일 seam `execute()` 뒤에 숨긴다. 진짜 병렬/durable resume이 정말 필요해지면
> *이 함수 내부만* 교체. UI·API·로그 계약은 안 바뀐다.

> **개발 원칙(중요)**: 모든 구현은 라이브러리 **공식문서를 직접 확인**한 뒤 작성한다(부록 A). 추측 금지.

---

## 3. 폴더 구조

```
agent-system/
├─ backend/
│  ├─ app/
│  │  ├─ main.py            # FastAPI 앱 + CORS + 고아 리퍼 + 라우터 등록           ✅
│  │  ├─ models.py          # SQLModel: Pipeline / Run / LogEvent + 상태·이벤트 상수  ✅
│  │  ├─ db.py              # 엔진 + create_all + PRAGMA(WAL·busy_timeout·FK)        ✅
│  │  ├─ schemas.py         # 요청/응답 Pydantic 모델 (RunStartRequest.inputs 등)    ✅
│  │  ├─ runs.py            # /api/runs/* (구조검증→백그라운드 실행·증분 폴링·취소·타임아웃·실행이력목록) ✅
│  │  ├─ pipelines.py       # /api/pipelines/* (CRUD — 그래프 저장·복원 + soft delete)   ✅
│  │  ├─ executor.py        # execute(graph, inputs, emit, …) seam + run_node 분기   ✅
│  │  ├─ graph.py           # validate_graph·graph_error·topo_sort·build_deps·gather_upstream·node_label ✅
│  │  ├─ agent_factory.py   # node.data -> Agent (범용 빌드 + NodeDeps{input_text} + output_type=str + tools attach) ✅
│  │  ├─ tools.py           # TOOL_REGISTRY — Agent에 붙는 도구 함수 모음(Phase 6 데모: 깡통 툴 2개, async 지연) 🔵
│  │  ├─ metrics.py         # 결과 -> 요약지표(토큰·비용·재시도) + 도구 호출(extract_tool_calls). 순수함수, DB 무관 ✅
│  │  ├─ runlog.py          # emit = LogEvent 1행 기록 + seq 채번 + run 합계 누적      ✅
│  │  ├─ sample_graph.py    # 공용 샘플 그래프 + 입력(run_cli·테스트가 공유)            ✅
│  │  └─ run_cli.py         # 눈으로 확인용 CLI 러너(하드코딩 그래프 end-to-end)        ✅
│  │  # (계획) flatten_graph(§7-Subflow)·router/loop 핸들러는 위 파일에 함수로 추가
│  ├─ tests/                # 49개 통과 (graph·agent_factory·executor·metrics·api_runs·api_pipelines + conftest: 도구 지연 0) ✅
│  ├─ .env.example          # ANTHROPIC_API_KEY=, OPENAI_API_KEY=, RUN_TIMEOUT_SECONDS=
│  └─ pyproject.toml        # 의존성
├─ frontend/                # 🔵 Phase 7 구현 중 (Vite+React+TS+@xyflow/react+shadcn) — 상세는 Frontend-Design.md
│  └─ src/
│     ├─ main.tsx · router.tsx · index.css       # 라우터 + RF CSS import + 디자인 토큰
│     ├─ lib/               # api·types·constants·routeData·useRunPolling·utils
│     ├─ pages/             # Pipelines · Editor · Logs · RunDetail · Error
│     ├─ run/RunView.tsx    # 실행 결과 렌더(플레이그라운드 서랍·상세 페이지가 공유)
│     ├─ editor/            # Canvas · Palette · Toolbar · Playground · validateGraph · nodeTypes
│     │   ├─ nodes/         #   Input · Agent · Output · NodeShell(공통 껍데기)
│     │   └─ panels/        #   Property · Input · Agent · Output (label·model·프롬프트만)
│     └─ components/ui/     # shadcn 컴포넌트
├─ Architecture.md          # ← 이 문서 (백엔드 설계 of record)
├─ Frontend-Design.md       # 프론트 에디터(Phase 7) 설계
├─ Redesign-Proposal.md     # v2 재설계 제안·결정 기록(근거)
├─ Simplification-Proposal.md  # v3 텍스트 단순화 결정·구현 기록(근거)
└─ TODO.md                  # 개발 순서 체크리스트
```

레이어별 책임:

1. **Frontend 캔버스**(🔵) — 드래그앤드롭 에디터. 그래프 레이아웃의 source of truth.
2. **API (FastAPI)**(✅) — 얇은 HTTP 경계. CRUD + run 시작(백그라운드) + 상태 폴링 + 구조 검증.
3. **Executor**(✅) — ≈120줄 핵심. 위상정렬 + 노드 루프 + 상태 이벤트 정규화. 단일 seam `execute()`.
4. **Agent factory**(✅) — `node.data` → `pydantic_ai.Agent` 런타임 생성.
5. **Persistence**(✅) — 그래프/입력은 JSON 컬럼으로 통째 저장. 노드 상태/출력 = LogEvent 행.

---

## 4. 노드 종류

> 공통 규칙: 모든 노드 `data`에 런타임 필드 `status`(`idle`|`running`|`done`|`error`)와 `output`이 있다.
> 실행 중 프론트가 ~1초 폴링으로 받아 `updateNodeData`로 채운다. 저장(`toObject()`) 시 런타임 필드는 제외 —
> 영속 그래프엔 **설계만** 담고, 실행 상태의 source는 LogEvent다(§5).

### 현재 구현된 3종 (Input · Agent · Output) ✅

#### (1) Input / 시작 입력 — 시작 노드 (파이프당 1개)

- **역할**: 워크플로우의 **시작 입력(자유 텍스트)** 을 deps로 하류 노드에 노출하는 루트. **설정이 없다**(v3 — 입력 양식·타입 개념을 제거).
- **입력**: 없음(루트). 실행 시 `/runs/start` 바디의 `{ inputs }` = `{"input": "<자유 텍스트>"}` 한 덩어리가 그대로 들어온다.
- **data 설정**: **없음.** Input 노드는 캔버스에 놓기만 하면 된다(우 패널엔 설명만).
- **출력(deps)**: `NodeDeps{ input_text, upstream }`(§7) — `input_text`는 실행 입력의 약속된 키 `input`에서 읽은 자유 텍스트.

> **질문지 = 한 텍스트의 인스턴스**: 시스템 코드는 "질문지"도 "입력 양식"도 모른다 — 그냥 텍스트 한 덩어리만 받는다. 라벨이 필요하면 **텍스트 안에 직접** 쓴다.
>
> ```
> [v3]  Input{ } (설정 없음)
>   실행 입력 = {"input": "사고 일시 → 작년쯤, 상대방 → 김OO"}   ← 질문지
>             = {"input": "<계약서 본문>\n상대방: ..."}            ← 계약서 검토
>             = 어떤 업무든 한 텍스트로
> ```
>
> 질문(라벨)을 파이프라인에 따로 저장하지 않는 trade-off를 감수한 선택이다 — 채우는 사람/외부 시스템이 텍스트 안에 라벨까지 포함한다(이유는 Simplification-Proposal §4). 입력을 정말 둘로 나눠야 하면 칸 개념을 도로 얹을 수 있다(엔진 seam 불변).

#### (2) Agent / 범용 LLM 노드 — **시스템의 핵심**

도메인 특화 노드를 따로 만들지 않는다. **노드 타입은 이 하나**이고, 역할은 **프롬프트로만** 정한다(출력은 항상 텍스트).

- **역할**: deps(입력 텍스트 + 상류 노드 출력)를 받아, 설정된 프롬프트로 LLM을 1회 실행하고 결과를 **순수 텍스트로** 출력.
- **입력 (모두 `deps` 한 통로로 — 역할=프롬프트 / 데이터=deps 분리)**:
  - `deps`(입력 텍스트 + **상류 출력**) — `NodeDeps`에 담아 **하나의 `@agent.system_prompt(ctx)`로** 사람이 읽기 좋은 블록으로 주입(프롬프트 문자열에 데이터를 박지 않음). 구현은 §7.
  - 상류 노드 출력 — `gather_upstream_outputs`로 모아 `deps.upstream`에 실음(이제 항상 텍스트). fan-in이면 들어오는 엣지 수만큼 여러 개. **`upstream` 키는 label이라 label 중복은 출력을 조용히 덮어씀 → `validate_graph`가 Agent label 고유성을 강제.**
  - 특정 입력에만 집중시키려면(옛 `fieldId`) **프롬프트로 지시**한다(예: "사고 일시 부분만 보고 판단해") — 별도 설정이 아니다(v3에서 `fieldId` 제거).
- **출력**: **항상 순수 텍스트(`output_type=str`)** — pydantic-ai 기본값. 구조화 출력·`jsonschema` 검증·자동 재시도(`retries`)는 제거. 노드 사이는 자연어로 흐른다(다음 LLM이 그대로 읽음). 구조가 꼭 필요한 노드(라우터로 들어가는 값·DB 저장)는 나중에 그 노드에만 다시 얹는다(Simplification-Proposal §3-3).
- **data 설정**: `label` / **`model` 드롭다운** / `systemPrompt` / (선택)`userPrompt` / **(선택, 🔵 Phase 6 데모)`tools`**(켤 도구 id 목록 — 우 패널 토글로 on/off).
  - model 후보: `anthropic:claude-sonnet-4-6`·`claude-opus-4-8`·`claude-haiku-4-5`, `openai-chat:<id>`. (bare `openai:`는 거부.)
- **역할은 프롬프트로만 정의** (예시):
  - _재질문 생성_: "부족한 답변의 빈틈을 메울 재질문 목록을 만들어라."
  - _정보 추출_: "본문에서 핵심 사실을 항목별로 정리하라."
  - _충분성 검토_: "답변이 충분한지 판단하고 이유를 적어라."

#### (3) Output / 결과 — 종료 노드 (파이프당 1개)

- **역할**: 상류 Agent 출력(텍스트)들을 `{ label: output }`로 집계해 run의 최종 결과로. (계획: `EXCLUDED` 상류는 제외.)
- **출력**: `final_result`(`{label: 텍스트}` dict) → Run에 저장 + 로그 노출.

### 계획된 3종 (Router · Subflow · Loop) ⬜

> **MVP는 위 3종으로 충분**하고, 아래는 **한 번에 하나씩** 추가한다(§10). 각 도입 방식은 §7에 설계.

| 노드 | 책임 | 얹히는 방식 | Phase |
| --- | --- | --- | --- |
| **Router** | LLM이 출구(sourceHandle)를 골라 **조건 분기**. 선택 안 된 가지에 `EXCLUDED` 전파 | 값 레벨 + 핸들 인지 gather | 2 |
| **Subflow** | 저장된 파이프라인을 **1개 노드**로 재사용(조립·중첩). `pipelineId` 참조 | 실행 전 flatten | 3 |
| **Loop** | `bodyPipelineId`를 **경계 while**로 반복(재질문↔재추출). 필수 `maxIterations` | run_node 핸들러 | 5 |

> **Tool은 노드가 아니다** — Agent에 붙는 `data.tools`(아래·Phase 6, 🔵 데모 구현됨). **Trigger도 노드가 아니다** — 입구 호출자(§13). 노드 타입 폭발을 막는다.

#### 갈래 파이프 예시 — fan-out → fan-in (새 노드 0개)

한 입력을 여러 **관점으로 나눠** 검토·재질문하고 마지막에 **통합검수 에이전트**로 모은다.

```
                  ┌→ 관점1 에이전트 → 관점1 재질문 에이전트 ┐
입력 Input ───────┼→ 관점2 에이전트 → 관점2 재질문 에이전트 ┼→ 통합검수 → Output
 (텍스트 1덩어리)  └→ … (관점N까지)              …       ┘  에이전트
```

- **전부 같은 Agent 노드.** 갈래 구분은 각 노드의 **프롬프트**로만(예: "사고 경위 부분만 보라" vs "피해 내용 부분만 보라").
- **그래프 모양**: Input outgoing N개(fan-out), 통합검수 incoming N개(fan-in). 둘 다 DAG라 `validate_graph`·`topo_sort`를 그대로 통과 — 실행 엔진 수정 불필요.
- **실행**: MVP는 순차(노드 하나씩). 갈래가 많으면 느릴 수 있다(병렬은 "도입 미정").

---

## 5. 데이터 모델 (SQLModel, 3 테이블)

```python
# models.py
def utc_now() -> datetime:                        # SQLite는 타임존을 저장 못 함(읽으면 naive)
    return datetime.now(timezone.utc).replace(tzinfo=None)   # → naive UTC로 통일(비교 TypeError 방지)

class Pipeline(SQLModel, table=True):       # 저장된 워크플로우
    id: int | None = Field(default=None, primary_key=True)
    name: str
    description: str | None = None
    graph: dict = Field(sa_column=Column(JSON))   # toObject() = {nodes, edges, viewport}
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    deleted_at: datetime | None = None            # soft delete — NULL=활성, 값=삭제됨(이력 FK 보존)

class Run(SQLModel, table=True):            # 1회 실행
    id: int | None = Field(default=None, primary_key=True)
    pipeline_id: int = Field(foreign_key="pipeline.id", index=True)
    status: str = STATUS_RUNNING                  # running | done | error  (⬜ 계획: + "pending")
    inputs: dict = Field(default_factory=dict, sa_column=Column(JSON))   # {"input": "<자유 텍스트>"} — 단순화 v3
    final_result: dict | None = Field(default=None, sa_column=Column(JSON))
    error: str | None = None
    total_tokens: int = 0                         # run 전체 토큰 합 (비용 표시용)
    total_cost: float = 0.0                       # tokens × 단가 합 (자체 비용 관리)
    created_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None
    # ⬜ 계획(Phase 4, §13): graph_snapshot: dict (enqueue 시점 graph 박제 — 버전 고정·감사)

class LogEvent(SQLModel, table=True):       # 실행 이벤트 1개 = 1행 (노드 상태 등)
    __table_args__ = (Index("ix_logevent_run_seq", "run_id", "seq"),)   # 증분 폴링용 복합 인덱스
    id: int | None = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="run.id")
    seq: int                                      # run 내 증가 순번 (재생 정렬용)
    node_id: str                                  # (⬜ Subflow는 "{subflowId}/{childId}" 접두사)
    event: str                                    # node_status | done | error  (⬜ tool은 나중)
    data: dict = Field(sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utc_now)
```

> **주의 — JSON 컬럼**: **새 dict로 재할당** 후 commit해야 변경이 반영된다(제자리 수정 금지).
> 그래프는 노드 종류마다 모양이 달라 반정형이므로 관계형으로 쪼개지 않고 JSON으로 통째 저장 → **새 노드 타입(Router/Subflow/Loop)을 스키마 변경 없이 흡수**.

> **주의 — 시각(naive UTC)·외래키(`PRAGMA foreign_keys=ON`)**: SQLite는 tz를 저장 못 해 naive로 통일(비교 TypeError 방지). FK는 기본 OFF라 연결마다 PRAGMA로 켜야 강제됨(db.py의 connect 리스너).

> **로그 입자**: 폴링 MVP는 노드별 **상태(running/done)·최종 출력 + 요약 지표**를 LogEvent로 남긴다(노드당 몇 행).
> `done` 이벤트 `data`에 `{ status, output, tokens, cost, duration_ms, attempts }`를 함께 기록(토큰은 `result.usage`, 비용은 `genai_prices.calc_price`, attempts는 `RetryPromptPart`+1). 도구를 쓴 노드는 `tool_calls`(`extract_tool_calls`)도 같은 `data`에 임베드(비면 키 생략 → 하위호환). run 합계는 `Run.total_tokens`·`total_cost`에 누적(runlog). **error 이벤트 data에도 `status:"error"`+`message`**를 실어 폴링이 분기 없이 읽음. (⬜ 계획: Router skip은 `status:"skipped"` 1행.)

---

## 6. API 엔드포인트

| 메서드 | 경로                  | 용도                                                                                                | 상태 |
| ------ | --------------------- | --------------------------------------------------------------------------------------------------- | ---- |
| POST   | `/api/runs/start`     | **구조 검증(422) → Run 생성 → executor 백그라운드 시작 → `{run_id}` 즉시 반환.** 바디 `{ pipeline_id, inputs }`(`inputs={"input": "..."}`) | ✅ |
| GET    | `/api/runs/{id}`      | **폴링**: run 상태 + 노드별 최신 상태/출력. **증분**: `?since=<seq>`면 이후 바뀐 노드만 + `cursor`        | ✅ |
| POST   | `/api/runs/{id}/cancel` | 실행 중 백그라운드 task를 `task.cancel()`. 멱등                                                       | ✅ |
| GET/POST/PUT/DELETE | `/api/pipelines`(`/{id}`) | Pipeline 목록(요약)/생성/조회/수정/삭제. graph(`toObject()`) 저장·복원. **삭제는 soft delete**(`deleted_at`) | ✅ |
| GET    | `/api/runs`           | **실행 이력 목록**(`RunSummary[]`, 최신순). `?pipeline_id=`로 필터. Pipeline join으로 `pipeline_name` 포함(soft-deleted 파이프라인 실행도 보존). 로그 목록 화면용 | ✅ |
| GET    | `/api/runs/{id}/logs` | 과거 run 재생(seq 정렬, 단계별 타임라인)                                                  | ⬜ 보류(상세는 `/api/runs/{id}`로 충분) |

> **구조 계약(✅)**: `start_run` → `_prepare_run`이 **한 세션(=한 트랜잭션)에서** 파이프라인 조회(없거나 soft-deleted면 404) → **`graph_error(graph)` 구조 검사(422)** → Run 생성을 처리한다. **Run을 만들기 전에** 422로 거부(유령 Run 방지 + 조회·생성 사이 TOCTOU 차단). `graph_error`는 `execute()`가 직접 쓰는 raise 스타일 `validate_graph`를 '문자열 or None' 모양으로 감싼 HTTP 입구용 어댑터다 — 검증 규칙은 `validate_graph` 한곳에만 있고, `execute()`의 내부 `validate_graph`는 그대로 둔다(§13 워커 자기방어 = 시작 검증은 '추가'지 대체가 아님). **입력 검증은 없다** — 입력이 자유 텍스트 한 덩어리라 검증할 타입·필수가 없다(v3에서 `validate_inputs` 제거).
>
> **(결정 — 느슨한 저장)** Pipeline CRUD(`POST`/`PUT`)는 그래프를 **검증 없이** 저장한다 — 에디터(Phase 7)에서 노드를 하나씩 놓는 **미완성 초안 저장**을 허용하기 위함. 따라서 구조 게이트는 **`/runs/start`(실행 시점)에 그대로 둔다**. 잘못된 그래프는 *저장은 되지만 실행은 422로 막힌다*. 저장 시점 검증(`graph_error` 재사용)은 에디터의 **'발행(publish)' 단계**가 생길 때 다시 검토한다(현재 ⬜ 보류).
>
> **(소프트 삭제)** `DELETE /api/pipelines/{id}`는 행을 지우지 않고 `Pipeline.deleted_at`만 찍는다 → `Run.pipeline_id`(실행 이력) FK가 유지돼 감사 기록이 보존되고 FK 위반 500도 차단된다. 목록·조회·실행(`/runs/start`)은 `deleted_at IS NULL`만 본다.
>
> **(실행 이력 목록 ✅ — Phase 7 프론트 선행 백엔드)** `GET /api/runs`는 Pipeline CRUD처럼 프론트(로그 화면)보다 먼저 떼어내 구현했다. `Run`⨝`Pipeline` join으로 `RunSummary`(id·pipeline_id·**pipeline_name**·status·created_at·finished_at·total_tokens·total_cost)를 최신순으로 돌려준다(노드별 상세는 빼고 가볍게 — 상세는 `GET /api/runs/{id}`). `?pipeline_id=`로 한 파이프라인 실행만 거를 수 있다. soft-deleted 파이프라인의 실행도 **이력 보존**을 위해 포함한다(FK가 살아 있어 join 성립). 라우트는 `""`를 `/{run_id}`보다 **먼저** 선언(등록 순서 매칭). 5가지 불변식은 안 건드리는 **읽기 전용 추가**다. `test_api_runs.py`가 검증(목록·필터·join 이름).

---

## 7. 실행 엔진 동작

### 데이터 통로 — 범용 deps (✅)

```python
# agent_factory.py — 입력은 자유 텍스트 한 덩어리(단순화 v3). 엔진은 "텍스트 + 상류 출력"만 안다.
@dataclass
class NodeDeps:
    input_text: str                                          # 시작 입력(자유 텍스트 한 덩어리)
    upstream: dict[str, str] = field(default_factory=dict)   # {nodeLabel: 출력 텍스트}

@agent.system_prompt                # 데이터(동적): 자동 주입
def inject_context(ctx: RunContext[NodeDeps]) -> str:
    d = ctx.deps
    lines = ["[입력]", d.input_text or "(미입력)"]
    if d.upstream:                                # 앞 노드 출력(fan-in이면 여러 개, 항상 텍스트)
        lines.append("\n[이전 단계 결과]")
        for label, out in d.upstream.items():
            lines.append(f"- {label}: {out}")
    return "\n".join(lines)
# 역할(정적): 우 패널 systemPrompt 는 Agent(system_prompt=...) 로 따로
```

> **출력 빌드**: `build_agent`는 항상 `output_type=str`로 Agent를 만든다(구조화 출력·`output_validator`·`jsonschema` 없음). 모델 확인은 `defer_model_check=True`로 실행 시점에 미뤄, API 키 없이도 빌드·단위 검증이 된다(TestModel/override, §12).

### 입력 계약 — 제거됨 (v3)

입력이 자유 텍스트 한 덩어리라 검증할 타입·필수가 없다 → `schema_from_fields`·`validate_inputs`·입력 타입 표(`_TYPE_TO_JSONSCHEMA`)·`find_input_node`를 모두 삭제했다. `/runs/start`는 **구조 검증(`graph_error`)만** 한다(§6).

### 그래프 처리 + 실행 루프 (✅)

```python
# graph.py — UI 데이터를 그대로 소비하는 순수 함수
def validate_graph(graph):    # Input 1·Output 1·빈 그래프 거부·Agent label 고유·Agent model 필수·미등록 tool id 거부·끊긴 엣지 거부
def topo_sort(nodes, edges):  # Kahn. 사이클이면 ValueError
def gather_upstream_outputs(node, edges, outputs, nodes_by_id):  # 직속 상류 Agent 출력(텍스트)을 {label: out}로
def build_deps(inputs):       # inputs["input"](자유 텍스트) → NodeDeps{input_text}

# executor.py — 단일 seam. emit(node_id, event, data). model_override는 테스트용 TestModel 주입.
async def execute(graph, inputs, emit, model_override=None, timeout=None) -> dict:
    validate_graph(graph)
    order = topo_sort(graph["nodes"], graph["edges"])
    deps = build_deps(inputs)                           # {"input": 자유 텍스트} → NodeDeps
    outputs = {}
    for node in order:                                  # 위상정렬 순서대로 노드당 1회
        upstream = gather_upstream_outputs(node, graph["edges"], outputs, nodes_by_id)
        try:
            outputs[node["id"]] = await run_node(node, deps, upstream, emit, model_override, timeout)
        except (asyncio.CancelledError, Exception) as e:
            e.partial_outputs = outputs                 # 부분 결과 보존
            e.failed_node = node["id"]
            await asyncio.shield(emit(node["id"], EVENT_ERROR, {"status": STATUS_ERROR, …}))
            raise                                       # 호출자(runs.py)가 부분결과+error로 마감
    return outputs[find_output_node(graph)["id"]]       # final_result
```

`run_node`는 노드 종류로 분기(Input/Agent/Output) → Agent는 `build_agent(node.data)`로 생성 → `agent.run()` 1회 →
시작·종료에 `emit`으로 상태(running/done)를 남기고, 종료 시 요약지표(`metrics.compute_metrics`)와 도구 호출 내역(`metrics.extract_tool_calls`)을 동봉. 노드 전체는
`async with asyncio.timeout(timeout)`으로 wall-clock 상한(비용 안전핀).

**상태 매핑**: 노드 시작 → `running` / 노드 종료 → `done`(+출력) / 예외 → `error`. (⬜ Router skip → `skipped`. SSE 토큰/툴은 나중.)

### 신기능을 얹는 방식 (⬜ 계획 — §2의 3가지 메커니즘)

- **Router(Phase 2) — 값 레벨**: `EXCLUDED = object()` 모듈 상수. Router의 `run_node`가 LLM으로 출구(sourceHandle)를 골라, 선택 **안 된** 출구로 나가는 엣지를 `excluded_edges`에 마킹. `gather_upstream_outputs`를 핸들 인지로 바꿔 그 엣지를 건너뛴다. execute 루프는 **"들어오는 엣지가 1개 이상인데 전부 비활성"** 일 때만 그 노드를 `EXCLUDED`+`skipped`로(루트 예외 — indegree 0인 Input은 안 죽음).
  > 🛑 **3가지 함정(검증이 잡음)**: ① `out is EXCLUDED`를 `out is not None`보다 **먼저** 검사(아니면 `EXCLUDED` 센티넬이 `gather_upstream_outputs`·`inject_context`를 타고 텍스트로 새어 들어감). ② skip 술어는 "활성 입력 0개"가 아니라 "**incoming ≥1인데 전부 비활성**"(Input 보호). ③ 현재 코드는 `sourceHandle`을 안 읽으므로 "1줄"이 아니라 **생산자 마킹 + 소비자 핸들 인지 + 루트 예외**의 3-파트 변경. `topo_sort`·`validate_graph`는 불변.
- **Subflow(Phase 3) — 실행 전 변환**: `execute` 첫 줄에 `graph = flatten_graph(graph, load_pipeline)` 한 줄. `flatten_graph`(순수 함수)가 Subflow 노드를 자식 nodes/edges로 치환(자식 id에 `{subflowId}/` 접두사) → 결과는 **평범한 단일 DAG**라 topo_sort·폴링·토큰 합산이 그대로 동작(재귀 execute의 emit 접두사·node_id 충돌·메트릭 부재를 회피). `load_pipeline`은 DB 접근이라 **선택 인자**로 주입(seam 순수성). 안전핀: `MAX_SUBFLOW_DEPTH` + 방문 pipelineId 집합(순환 방지).
- **Loop(Phase 5) — 새 핸들러**: Loop의 `run_node`가 `for i in range(maxIterations): out = await execute(body, …); if satisfies(out, until): break`. **`maxIterations` 필수**(timeout은 노드 1회 상한이지 루프 횟수 상한이 아님). `ModelRetry`(per-agent 게이트)와 혼동 금지.
- **Tool(Phase 6, 🔵 데모 구현) — Agent에 attach**: `build_agent`가 `data.tools`의 id를 `TOOL_REGISTRY`(`tools.py`)에서 함수로 찾아 `Agent(tools=[...])`로 붙인다(공식 문서: RunContext 없는 plain tool은 평범한 함수 리스트를 그대로 전달, async도 가능). 개발자가 레지스트리에 구현, 비개발자는 우 패널 **토글**로 켠다. **방어 2단**(model 검사와 같은 패턴): `validate_graph`가 레지스트리에 없는 tool id를 **실행 전 거부**하고, `build_agent`는 손상·옛 그래프(비-리스트·중복·미등록 id)를 조용히 무시한다. 데모 툴 2개(`download_file`·`register_followup`)는 **항상 성공하는 async 깡통**(실제처럼 `asyncio.sleep` 지연, 테스트는 conftest가 0으로). **툴 호출 로그 노출(✅)**: 실행이 끝난 뒤 `metrics.extract_tool_calls`가 `result.all_messages()`를 훑어(=`_count_attempts`와 같은 순회) 호출(ModelResponse의 `ToolCallPart`)과 반환(ModelRequest의 `ToolReturnPart`)을 `tool_call_id`로 짝지어 `{name, args, result}` 리스트를 만들고, **기존 `done` 이벤트 data에 `tool_calls` 키로 임베드**한다(비어 있으면 키 자체를 빼 하위호환). `NodeState`/프론트 `RunView`에 필드를 더해 노드별로 접이식(`<details>`)으로 보여준다 — 새 이벤트 타입·DB 마이그레이션·폴링 집계 변경 없음. **보류(⬜)**: delegation usage 합산.

> **확장 대비(선택)**: `run_node`의 if/elif를 `NODE_HANDLERS` dict 디스패치로 리팩터(동작 불변)해 두면 새 노드 추가가 "함수 1개 + 한 줄"로 끝난다. (현재는 아직 if/elif.)

---

## 8. 상태/이벤트 계약 + 프론트 함정

> **상수 중앙화**: event 종류(`EVENT_NODE_STATUS`/`EVENT_DONE`/`EVENT_ERROR`)와 status 값(`STATUS_RUNNING`/`STATUS_DONE`/`STATUS_ERROR`)은 `models.py`에 상수로 정의. 생산자(executor)·소비자(runlog·runs·테스트)가 import해 오타를 막는다.

**이벤트 1개 = LogEvent 행** (같은 모양 → 폴링·재생·향후 SSE가 같은 렌더러 공유):

- **서버(폴링)**: `/runs/{id}`가 노드별 최신 상태/출력을 JSON으로 반환(`ensure_ascii=False`로 한글 가독성). 증분: `?since=cursor`.
- **클라(폴링)**: `axios`로 ~1초 GET → 변한 노드만 `updateNodeData`. `status`가 `done`/`error`면 멈춤.
- **(나중) SSE 타이핑**: `emit`만 `asyncio.Queue`+`StreamingResponse`로 교체. 본체·LogEvent·UI 계약 불변.

**프론트 함정 체크리스트** (🔵 Phase 7 구현 중 — 아래는 이미 코드에 반영됨, 상세는 [Frontend-Design.md](./Frontend-Design.md)):

- 패키지는 `@xyflow/react`. `import '@xyflow/react/dist/style.css'` **필수**(없으면 노드 안 보임).
- `nodeTypes`는 **모듈 스코프 상수**(컴포넌트 안에서 만들면 무한 리렌더).
- 훅(`useReactFlow` 등) 쓰는 컴포넌트는 전부 `<ReactFlowProvider>` 안.
- `node.data` 직접 변경 금지(항상 새 객체). 드롭 위치는 `screenToFlowPosition`.
- 노드 안 `<input>/<textarea>`엔 `className="nodrag"`(없으면 노드가 끌려감).
- 폴링 응답마다 전체 `setNodes` 금지 → **변한 노드만** `updateNodeData(nodeId, …)`.
- **(Router용)** 한 노드에 source Handle 여러 개 → **각 핸들에 고유 id 필수**. 동적 핸들은 `useUpdateNodeInternals`.
- **(Subflow용)** `parentId`는 *시각 그룹*일 뿐 실행 단위가 아님 — Subflow는 `pipelineId` 참조만 박고 실행은 백엔드 flatten.
- **터치 미지원**: 팔레트 DnD는 HTML Drag-and-Drop이라 태블릿 미지원(데스크톱 전제 — §11).

---

## 9. 의존성 (최소, 버전 핀)

- **backend** (`pyproject.toml`):
  - `fastapi>=0.136,<1` · `uvicorn>=0.49,<1`
  - `pydantic-ai-slim[openai,anthropic]>=1.106,<2` — v2에서 동작 변경(bare `openai:` 등)이라 상한
  - `sqlmodel>=0.0.38,<0.1` · `python-dotenv>=1.2,<2`
  - `genai-prices>=0.0.56,<1` · `anyio>=4,<5` — 비용계산(metrics)·스레드 오프로드(runs/runlog/main). 직접 import하므로 명시(전엔 pydantic-ai/starlette에 묻어 따라옴)
  - ~~`jsonschema`~~ — **v3에서 제거**(출력 스키마·입력 검증이 사라져 코드에서 더는 import하지 않음 → `pyproject.toml`에서도 삭제).
  - (dev) `pytest>=8,<9` · `httpx>=0.27,<1`(FastAPI TestClient가 내부적으로 사용)
  - `.env`: `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `FRONTEND_ORIGIN` / `RUN_TIMEOUT_SECONDS`(기본 120)
- **frontend** (🔵 Phase 7): `react@^19` · `@xyflow/react@^12` · `axios` · `react-router-dom@^7` · `tailwindcss@^4`(+`@tailwindcss/vite`) · shadcn(radix-ui·lucide·sonner 등). (`@microsoft/fetch-event-source`는 SSE 단계에서만.)

---

## 10. 로드맵 — "한 PR = 한 개념"

> 입문자 제약을 1급으로 존중한다. 각 단계는 **독립 PR·독립 배포**이며 §2의 5가지 불변식을 깨지 않는다. 상세 체크리스트는 [TODO.md](./TODO.md).

| Phase | 내용 | 검증 | 상태 |
| --- | --- | --- | --- |
| **0** | **deps 범용화** (질문지 전용 deps → 범용 입력; v3에서 텍스트 한 덩어리로 더 단순화) | `test_executor`·`test_api_runs` 통과 + `run_cli test` 동일 동작 | ✅ |
| **1** | ~~**입력 계약 검증** (`schema_from_fields`·`validate_inputs`·타입 허용목록 → 422)~~ | — | ⛔ v3에서 제거 |
| **v3** | **텍스트 단순화** (입력·출력 전부 str, `inputSchema`·`outputSchema`·`fieldId`·입력 타입 삭제) | `pytest` 38개 통과 + 프론트 `tsc`/`build`/`eslint` 통과 | ✅ |
| **2** | **라우터** (EXCLUDED + excluded_edges + 핸들 인지 gather + 루트 예외 술어) | 한 출구만 실행, 하류 skipped, **Input 안 죽음** | ⬜ |
| **3** | **서브플로우** (`flatten_graph` + execute `load_pipeline` 인자 + depth/cycle 가드 + `/pipelines/{id}/io`) | 부모-자식이 단일 DAG로 펼쳐져 실행, 순환 ValueError | ⬜ |
| **4** | **프로덕션** (Run에 `graph_snapshot`/`pending`[Alembic 1회] + `app/worker.py` 단일 워커 + 내부 API 키) | enqueue된 pending을 워커가 done으로 마감 | ⬜ |
| **5** | **루프** (Loop 노드 + 경계 while + maxIterations + until 미정의 동작 명시) | until 충족/maxIterations 도달로 종료(무한 없음) | ⬜ |
| **6** | **도구** (`TOOL_REGISTRY` + build_agent attach + validate_graph tool id 검증 + `extract_tool_calls`→done.tool_calls→RunView 노출; ⬜ delegation usage 합산) | 도구가 Agent에 등록·호출되고 실행 화면에 이름·인자·반환이 보임(데모 깡통 툴 2개) | 🔵 |
| **7** | **프론트 에디터** (커스텀 노드 + 캔버스 + 속성 패널[label·model·프롬프트] + 실행 플레이그라운드 + 로그 화면 + isValidConnection) | 비개발자가 직접 조립·편집·실행 | 🔵 |

> **백엔드 선행 후보 → ✅ 완료**: Phase 7의 일부인 **Pipeline CRUD API(`/api/pipelines`)** 와 **실행 이력 목록 API(`GET /api/runs`)** 를 프론트보다 먼저 백엔드만으로 떼어내 구현했다(§6). 남은 Phase 7은 이 API들을 쓰는 **프론트 에디터**이고, **MVP(목록·에디터·캔버스·노드 3종·속성 패널·플레이그라운드·로그 화면)까지 도달**했다 — 검증 가드·토스트, 잔여 다듬기는 [Frontend-Design.md](./Frontend-Design.md) 참조.

> **⚠️ 동기화 메모**: [Frontend-Design.md](./Frontend-Design.md) §5·§8 일부는 아직 v2 모델(`inputSchema`·`outputSchema`·`fieldId`·입력 타입 빌더)을 설명한다 — **프론트 코드는 이미 v3로 단순화됨**(텍스트 박스 1개·`label·model·프롬프트`만). 그 문서는 별도로 동기화 필요(Simplification-Proposal §7).

### 도입 미정 (필요성 확인 후) 🟡

- 🟡 **실시간 타이핑(SSE)**: 폴링 → SSE 토큰 스트리밍. `emit`만 큐+`StreamingResponse`로 교체.
- 🟡 **진짜 병렬 / durable resume**: 갈래가 많아 순차가 너무 느리거나 중단-재개가 필요해지면 — `execute()` **내부만** 교체(병렬) 또는 Agent를 `TemporalAgent`로 래핑(durable). UI·로그 계약 불변. (부록 C)

---

## 11. 가정 및 주의사항

- **단일 사용자·인증 없음**(MVP). 다중 사용자는 `User` 테이블 + Pipeline `owner_id`(나중).
- **SQLite**로 시작. 동시성이 커지면 SQLModel로 Postgres 전환 용이(§13).
- **입력은 자유 텍스트 한 덩어리**(v3). 입력 타입(`text`/`number`/…)·입력 양식(칸) 개념을 제거 → 입력을 둘로 나눠야 할 워크플로우가 정말 생기면 칸 개념을 도로 얹는다(엔진 seam 불변, Simplification-Proposal §4).
- **단일 워커로 시작**(프로덕션). 다중 워커 동시성(`SKIP LOCKED`·멱등키)은 디버깅이 어려워 실제 부하 확인 후로 미룸(§13).
- **데스크톱 전제**. 태블릿이면 팔레트 DnD를 Pointer Events로 재설계 필요(§8).
- **타입드 와이어링 미채택**: 노드 출력↔입력 스키마 강제 일치는 안 한다. `execute`는 포트 타입을 안 보고 label로만 키잉 → 연결 검증은 프론트 `isValidConnection`(UI 가드, Phase 7)에서만. (부록 C)
- **비용·폭주 방지**: per-run **타임아웃**(`RUN_TIMEOUT_SECONDS`, 기본 120)은 ✅. 노드별 토큰 상한은 나중. Loop는 `maxIterations` 필수(§7).
- **고아 task 정리**: 서버 시작 시 오래된 `running` Run을 `error`로 마감하는 리퍼(main.py).
- **마이그레이션**: `create_all()`은 기존 테이블에 컬럼 추가 못 함 → §13 `graph_snapshot` 추가 시 **Alembic** 1회(Phase 4에서만).
- **(MVP 범위 밖) PII 거버넌스**: 답변은 민감정보지만 MVP는 평문 저장·로깅·LLM 전송 그대로. 보존·마스킹·DPA는 프로덕션 전환(§13)에서 별도 검토.

---

## 12. 검증 방법 (end-to-end)

1. **백엔드 기동**: `cd backend && uvicorn app.main:app --reload`. `/docs` 라우트 + 시작 시 `dev.db`·3테이블·WAL 생성 확인.
2. **단위/통합**: `pytest` (현재 **49개 통과**). 핵심: `build_deps`(inputs["input"] 텍스트 추출), `gather_upstream`(label 집계), `validate_graph`(Input/Output 개수·label 고유·model 필수·미등록 tool id 거부·끊긴 엣지), **도구**(`agent_factory`: tools 등록·None/문자열/중복 방어, `graph`: 미등록 id 거부, `metrics`: `extract_tool_calls` tool_call_id 짝짓기·멀티스텝 순서·반환 누락·dict 정규화, `executor`: done.tool_calls 임베드·툴 없으면 키 생략), Pipeline CRUD(`api_pipelines`: 저장↔복원·부분수정·null graph·soft delete), 실행 이력 목록(`api_runs`: `GET /api/runs` join·필터), end-to-end(`run_cli`의 SAMPLE_GRAPH).
3. **눈으로 확인**: `python -m app.run_cli test` → Input→Agent→Output이 `running→done`으로 흐르고 `final_result`(재질문 텍스트) 출력(API 키 없이 TestModel).
4. **구조 계약**: `/runs/start`에 구조가 깨진 그래프(Input 2개·사이클·Agent model 누락·미등록 도구 id 등) → **422 거부** 확인.
5. **실행(폴링)**: 얇은 답변 텍스트로 Run → ~1초 폴링으로 노드 `running→done`, 출력이 텍스트로 채워지고 `final_result`가 합리적.
6. **취소·타임아웃**: 실행 중 `cancel` → `error` 마감 / 타임아웃 초과 → `error` 마감.

> API 키 없이 검증하려면 `TestModel`(정상 더미)을 끼운다 — `test_agent_factory`는 `agent.override(model=TestModel())`로 **모든 Agent 출력이 순수 텍스트(str)** 임을 확인하고, `test_executor`는 `model_override`로 end-to-end를 검증한다.

---

## 13. 프로덕션 재사용 경로 (큐 + 단일 워커) ⬜ Phase 4

> MVP는 **사람이 캔버스에서 만들고 지켜보는** 도구다. 이 장은 그 파이프라인을 **회사 서비스가 고객 입력마다 자동 실행**하는 운영 경로다.
> 핵심: **에디터(사람)와 워커(서비스)는 같은 `execute()` seam을 공유**한다 — 재작성 없이 입구만 하나 더 단다.

```
[회사 서비스]                         [agent-system]
고객 입력 제출(폼 작성 완료)
   │ ① POST /api/runs/start (mode=enqueue): Run(status="pending") + graph_snapshot 박제
   ▼
Run(status="pending")  ◀── 실행 시점 graph 스냅샷 박제(버전 고정·감사)
   │
   ▼ ② 단일 크론 워커가 주기적으로 pending 조회 → claim(UPDATE…WHERE status='pending')
worker: execute(graph_snapshot, inputs, emit→DB)   ← 같은 seam, 같은 마감 로직
   │
   ▼ ③ Run.final_result=결과, status="done"
   ▼ ④ 서비스가 Run 결과를 읽어 고객에게 전달
```

**핵심 설계 4가지:**

1. **큐 = `Run` 테이블 재사용** — 새 인프라 0. "대기 중인 작업"은 `status="pending"`인 Run 1행. enqueue = Run 생성, 워커 = pending 처리.
2. **버전 스냅샷(가장 중요)** — enqueue 시 그 순간의 graph를 `Run.graph_snapshot`에 박제. 나중에 파이프라인이 수정/삭제돼도 ① 큐에 든 작업·과거 실행이 안 흔들리고, ② "이 결과는 정확히 어떤 로직으로 나왔나"를 재현·감사할 수 있다(법무 필수).
3. **단일 워커** — `python -m app.worker`가 cron으로 기동해 pending을 `UPDATE … WHERE status='pending'` rowcount로 claim → 같은 `execute()` 실행 → runs.py의 마감 로직 재사용. (다중 워커는 `SELECT … FOR UPDATE SKIP LOCKED`가 필요해 실제 부하 확인 후로.)
4. **UI 불필요** — fire-and-forget. 서비스는 결과(`Run.final_result`)만 읽는다.

> **변경 불변식**: 이 경로를 추가해도 §2의 5가지 불변식은 그대로다. 바뀌는 건 **입구(누가 enqueue/실행하나)** 와 **저장 필드 1개(graph_snapshot)** 뿐.

---

## 부록 A. 참고 자료 (공식문서 — 구현 전 확인)

- Pydantic AI: https://ai.pydantic.dev/ (Agent, `output_type=str`(기본값), deps, `@agent.system_prompt`, `defer_model_check`, **`Agent(tools=[함수])`로 도구 attach(Phase 6 데모 — async 평범한 함수)**; agent delegation·`@agent.tool` 동적 등록은 후속. `StructuredDict`·`output_validator`는 **v3에서 미사용** — Phase 2 재도입 후보)
- pydantic-graph: https://ai.pydantic.dev/graph/ (미사용. 부록 C 참조)
- React Flow v12: https://reactflow.dev/ (custom nodes, sub-flows, multiple handles, `isValidConnection`, `updateNodeData`, `toObject`)
- FastAPI SSE: `StreamingResponse(media_type="text/event-stream")`, `sse-starlette`
- SQLModel: https://sqlmodel.tiangolo.com/ (JSON 컬럼 = `Field(sa_column=Column(JSON))`)
- jsonschema: ~~https://python-jsonschema.readthedocs.io/~~ — **v3에서 제거**(출력 스키마·입력 검증이 사라져 의존성에서도 삭제)
- 경쟁 제품 패턴(설계 근거): n8n·Dify·Rivet·Langflow (Sub-workflow·IF/Switch·Loop·control-flow-excluded)

## 부록 B. 용어 설명 (입문자용)

| 용어 | 한 줄 설명 |
| --- | --- |
| **DAG** | 화살표가 한 방향이고 되돌아오는 고리가 없는 그래프. 우리 파이프라인의 모양 |
| **위상정렬 / Kahn** | 화살표 순서를 어기지 않게 노드를 일렬로 세우는 것. Kahn은 대표 알고리즘 |
| **seam(이음새)** | 나중에 통째로 갈아끼우려고 만든 "교체 지점". 여기선 `execute()` |
| **deps / `deps_type`** | Agent에 넘기는 의존성(입력 텍스트·상류 출력). `NodeDeps`에 담아 주입 |
| **input_text** | Input 노드가 deps로 넘기는 **자유 텍스트 한 덩어리**(실행 입력 `{"input": "..."}`). 질문지도 이 텍스트의 한 인스턴스 (v3 — 옛 `inputSchema` 대체) |
| **`output_type=str`** | Agent 출력은 **항상 순수 텍스트**(pydantic-ai 기본값). v3에서 출력을 이걸로 통일 |
| **StructuredDict / output_validator** | (v2 개념·**v3 미사용**) JSON 스키마 dict 출력 + 검증 함수. 라우터·도구 단계에서 "그 노드에만" 재도입 후보 |
| **EXCLUDED**(계획) | Router가 선택 안 한 가지를 하류로 가지치기하는 특별한 값(sentinel) |
| **flatten**(계획) | Subflow를 실행 직전 자식 노드들로 펼쳐 단일 DAG로 만드는 변환 |
| **fan-out / fan-in** | 한 노드에서 갈래로 갈라짐 / 여러 갈래가 한 노드로 합쳐짐 |
| **폴링(polling)** | 클라가 일정 간격으로 "다 됐어요?"를 GET으로 묻는 방식. MVP의 실시간 방법 |
| **toObject** | 캔버스 전체를 `{nodes, edges, viewport}` JSON으로 추출 |

## 부록 C. 왜 pydantic-graph를 안 쓰는가 (정직한 비교)

- **안정판(BaseNode) API**: 노드의 `run()` *반환 타입 주석*으로 엣지(그래프 위상)를 정의 → 그래프 모양이 **파이썬 소스코드에 정적으로** 박힌다. UI는 소스코드 주석을 못 만들므로, 매핑하려면 런타임 메타프로그래밍이 필요 — 입문자에게 가혹하고 공식문서도 "입문자 친화 아님"이라 명시.
- **데이터 주도 빌더(GraphBuilder)**: 엣지를 *데이터*로 조립할 수 있어 UI와 형태가 맞지만, **내장 상태 영속(durable resume)이 없다** → durable이 필요하면 그건 별도 `durable_execution` 계층(`TemporalAgent`/`DBOSAgent`)의 일이다.
- **결론**: 현 수요(조건 분기·조립·경계 루프)는 **`EXCLUDED` sentinel + flatten + 경계 while**(코드 기반 programmatic hand-off, stable)로 충분하다. `for`/`dict`/정렬로 한 화면에서 전체 흐름을 따라가고 `print`로 디버깅할 수 있다. **진짜** 자유 사이클·durable이 검증된 수요가 되면 그때 `execute()` 내부만 교체(UI·로그 계약 불변).
