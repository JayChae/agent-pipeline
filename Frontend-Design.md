# agent-system 프론트엔드 설계서 (Phase 7 — 노드 에디터)

> 마우스로 에이전트를 **컴포넌트처럼 조립·연결**해 워크플로우를 설계·실행·모니터링하는
> 웹 노드 에디터의 **프론트엔드** 설계 문서.
> 백엔드는 이미 구현 완료([Architecture.md](./Architecture.md) Phase 0·1 + Pipeline CRUD). 이 문서는 그 위에 얹는 화면을 다룬다.

| 항목      | 내용                                                                 |
| --------- | -------------------------------------------------------------------- |
| 문서 상태 | **프론트 설계 — 구현 중.** Architecture.md Phase 7에 해당. **1~7단계(셋업·기초계층·라우터·목록·에디터 셸/캔버스/노드 3종·팔레트 DnD/연결·속성 패널·저장/불러오기·실행+폴링+RunView)는 구현 완료**(§2·§4~§10-1; 정적 게이트 통과, 6·7단계 브라우저 E2E는 사용자 확인 권장). **7단계 핵심 MVP 도달** — 실행 서랍은 **"플레이그라운드"**(§9 구현 메모 참조). 다음은 **8단계(검증 가드+토스트)·10단계(로그 화면)**. 프론트가 의존하는 **선행 백엔드 1개**(`GET /api/runs`, §5-5)도 **이미 구현·테스트 완료**(전체 54개 통과) |
| 작성일    | 2026-06-06                                                           |
| 전제      | 백엔드 ✅ 완료 · 디자인 시스템([DESIGN.md](./DESIGN.md)) ✅ 존재 · 프론트는 빈 Vite 스캐폴드 |
| 핵심 원칙 | **shadcn 최대 활용 · 상태/`useEffect` 최소 · 백엔드 계약을 그대로 따른다** |

> **이 문서의 사용법(분석 → 제안 → 수정)**: 각 큰 결정은 `결정 Dn`으로 표시하고 **선택지 + 장단점 + 추천**을 함께 적었다.
> 읽고 추천이 마음에 안 드는 곳만 골라 말해주면 그 부분만 바꾼다. 코드는 합의 후 작성한다.

---

## 0. 한눈에 보기 (TL;DR)

- **화면은 4개**: ① **파이프라인 목록**(`/`) ② **에디터**(`/editor/:id`) ③ **로그 목록**(`/runs`) ④ **실행 상세**(`/runs/:runId`). 실행 자체는 에디터 안의 **Drawer(서랍)** 로 시작·관찰한다.
- **에디터 3분할**: 좌 **팔레트**(노드 드래그) · 중 **캔버스**(`@xyflow/react`) · 우 **속성 패널**(선택 노드 편집).
- **상태는 딱 3덩어리만 직접 관리**: ① 캔버스의 `nodes`/`edges`(React Flow 훅) ② 선택된 노드 id ③ 실행 폴링 상태.
  나머지(파이프라인 목록·단건)는 **react-router v7 loader**로 불러와 `useEffect`를 안 쓴다.
- **`useEffect`는 단 한 곳** — 실행 상태 **폴링 훅**(`useRunPolling`) 하나로 격리. setInterval로 ~1초마다 `GET /api/runs/{id}?since=cursor` → 바뀐 노드만 `updateNodeData`.
- **모든 UI는 shadcn**(Button·Card·Input·Textarea·Select·Switch·Sheet·Badge·Sonner). 색·폰트·모서리는 **DESIGN.md 토큰**을 Tailwind v4 `@theme`에 한 번 심어 재사용.
- **백엔드 계약은 거의 그대로**: API 응답 모양을 TS 타입으로 1:1 옮기고, `node.type`은 `"input"|"agent"|"output"`, 노드 설정은 `node.data`에 백엔드가 읽는 키 그대로 저장. **유일한 백엔드 추가**는 로그 목록용 작은 읽기 엔드포인트 `GET /api/runs` 1개(D5·§3·§5-5) — **이미 구현·테스트 완료**.

```
[파이프라인 목록 /]                      [에디터 /editor/:id]
 ┌───────────────┐                      ┌──────┬───────────────┬────────────┐
 │ + 새 파이프라인 │   클릭/생성 ──▶       │ 팔레트│   캔버스        │  속성 패널  │
 │ ◻ 카드 그리드   │                      │(드래그)│ (노드 연결)     │ (노드 편집) │
 │  - 이름/설명    │   ◀── 저장(PUT)      │ Input │  Input→Agent→ │ label/model │
 │  - 수정/삭제    │                      │ Agent │      Output    │ prompt/...  │
 └───────────────┘                      │ Output│                │            │
                                         └──────┴───────────────┴────────────┘
                                                  │  ▲ Run 버튼 → Drawer(입력폼 → 실행 → 실시간 상태)
                                                  ▼  │  ~1초 폴링 GET /api/runs/{id}
                                            POST /api/runs/start  ─────────────▶ 백엔드(실행 중)

[로그 목록 /runs]                        [실행 상세 /runs/:runId]
 ┌───────────────────┐                  ┌───────────────────────────────┐
 │ 실행 이력 테이블     │   행 클릭 ──▶     │ run 상태·총비용·노드별 결과 카드  │
 │  파이프라인/상태/시각 │                  │  (Drawer의 RunView 재사용,      │
 │  토큰·비용          │  ◀── 뒤로        │   GET /api/runs/{id} 한 건)     │
 └───────────────────┘                  └───────────────────────────────┘
        ▲ GET /api/runs (신규·작은 읽기 엔드포인트)
```

---

## 1. 설계 원칙 (이 문서가 끝까지 지키는 것)

사용자 요구(미니멀·입문자 친화·shadcn·상태 최소)를 **검증 가능한 규칙**으로 바꾼 것:

| # | 원칙 | 구체적 규칙 |
| --- | --- | --- |
| ① | **shadcn 최대** | 직접 만드는 컴포넌트는 "노드 본체"·"패널 레이아웃"뿐. 버튼·입력·선택·스위치·서랍·뱃지·토스트는 전부 shadcn |
| ② | **상태 최소** | 직접 `useState`로 드는 상태는 §6의 3덩어리만. 서버 데이터는 router loader가 들고, 파생값은 계산(state로 안 둠) |
| ③ | **`useEffect` 최소** | 폴링 1곳(`useRunPolling`)에만 둔다. 데이터 로딩·저장은 loader/action으로 — `useEffect` 금지 |
| ④ | **계약을 따른다** | 백엔드 응답·`node.data` 키·`node.type` 문자열을 **있는 그대로** 쓴다. 프론트가 멋대로 이름을 바꾸지 않는다(§5) |
| ⑤ | **백엔드가 진짜 게이트** | 프론트 검증은 "친절한 안내"일 뿐. 최종 거부는 백엔드 422가 한다(§11). 프론트는 그 422 메시지를 그대로 보여준다 |

> **왜 상태·`useEffect`를 줄이나** — 입문자에게 가장 어려운 버그가 "언제 다시 그려지나(리렌더)"와 "effect가 두 번 도는 문제"다.
> 상태를 적게 들고 effect를 한 곳에 모으면, 화면이 왜 그렇게 보이는지 **눈으로 따라가기** 쉬워진다.

---

## 2. 기술 스택 & 셋업

### 2-1. 이미 설치된 것 (package.json 확인 완료)

| 패키지 | 버전 | 용도 |
| --- | --- | --- |
| `react` / `react-dom` | ^19 | UI |
| `@xyflow/react` | ^12 | 노드 캔버스(React Flow v12) |
| `react-router-dom` | ^7 | 라우팅 + **loader/action**(데이터 로딩) |
| `axios` | ^1 | API 호출 |
| `tailwindcss` + `@tailwindcss/vite` | ^4 | 스타일(이미 `index.css`에 `@import "tailwindcss"`) |

### 2-2. 아직 없는 것 → 셋업 필요

1. **shadcn/ui** — 아직 `components.json`도, `@/` 경로 별칭도 없다.
   - Tailwind **v4** + React **19** 조합이라 최신 CLI 필요: `pnpm dlx shadcn@latest init`.
   - `@/` 별칭을 위해 (ⓐ) `tsconfig.json`·`tsconfig.app.json`에 `"paths": { "@/*": ["./src/*"] }`, (ⓑ) `vite.config.ts`에 `resolve.alias` 추가, (ⓒ) `@types/node`는 이미 있으니 `path` 사용 가능.
   - 필요한 컴포넌트만 추가: `button card input textarea select switch label sheet badge sonner dialog dropdown-menu tabs`. (✅2단계에서 파괴적 삭제 확인용 `alert-dialog` 추가.)
   - ✅ **실제 구현(1단계)**: `shadcn@latest`가 **4.10(프리셋 방식)**이라 `--base-color` 옵션이 없어졌다 → `pnpm dlx shadcn@latest init --template vite --base radix --preset nova`로 진행(Nova=lucide 아이콘). 별칭은 **TS6에서 `baseUrl`이 deprecated**(TS7에서 제거 예정)라 `baseUrl` 없이 **`paths`만** 둔다(`paths`는 tsconfig 위치 기준으로 해석돼 정상 작동). 프리셋이 `radix-ui`·`lucide-react`·`tw-animate-css`·`class-variance-authority`·`next-themes`(sonner용)·`@fontsource-variable/geist`까지 설치 — Geist는 안 쓰므로 import 제거하고 `--font-sans`는 DESIGN 폴백으로 교체(§2-3).
2. **`@xyflow/react` CSS** — `main.tsx`에서 `import '@xyflow/react/dist/style.css'` **필수**(없으면 노드가 안 보인다 — §13 함정).

### 2-3. 디자인 토큰 심기 (DESIGN.md → Tailwind v4 `@theme`)

Tailwind v4는 `@theme`에 CSS 변수를 선언하면 `bg-brand-green` 같은 유틸리티가 자동 생성된다. DESIGN.md 색을 한 번만 옮긴다.

```css
/* index.css */
@import "tailwindcss";

@theme {
  /* 브랜드 (DESIGN.md colors) */
  --color-brand-green: #00ed64;       /* 주요 CTA */
  --color-brand-green-dark: #00684a;  /* 링크/보조 */
  --color-brand-green-soft: #c3f0d2;  /* 성공 뱃지 배경 */
  --color-teal-deep: #001e2b;         /* 헤더/사이드 어두운 띠 */
  --color-teal-mid: #00684a;
  /* 면/선/글자 */
  --color-canvas: #ffffff;
  --color-surface: #f9fbfa;
  --color-hairline: #e1e5e8;
  --color-ink: #001e2b;               /* 본문 */
  --color-slate: #3d4f5b;             /* 보조 글자 */
  --color-steel: #5c6c7a;             /* 3차 글자 */
  /* 상태(노드 status용 — 아래 §9에서 사용) */
  --color-status-running: #fa6e39;    /* accent-orange: 실행 중 */
  --color-status-done: #00ed64;       /* brand-green: 완료 */
  --color-status-error: #f06bb8;      /* accent-pink 계열: 오류 (또는 빨강) */
  /* 모서리 — DESIGN.md: 카드 12px, 버튼은 pill */
  --radius-card: 12px;
}
```

> **shadcn 색 토큰과의 연결** — shadcn은 `--primary`, `--background` 등 자기 변수를 쓴다. `init` 후 생성되는 `:root` 블록에서
> `--primary: var(--color-brand-green)`, `--primary-foreground: #001e2b`(on-primary), `--background: #ffffff`처럼 **DESIGN.md 값으로 덮어쓰면** 모든 shadcn 컴포넌트가 자동으로 MongoDB 톤이 된다.
> **버튼은 pill** — DESIGN.md의 "버튼은 항상 `{rounded.full}`" 규칙에 맞춰 Button 기본 클래스에 `rounded-full`을 더한다.

> ✅ **실제 적용(1단계)** — `init`(radix-nova)이 만든 `index.css`는 위 그림보다 복잡하다: `@import "tailwindcss"` + `tw-animate-css` + `shadcn/tailwind.css`, **`@theme inline`** 블록(색을 `var(--*)`로 매핑 + OKLCH 중립색), `:root`/`.dark`. 그래서 토큰은 **생성물 위에 병합**했다 — ⓐ 위 브랜드/상태색은 **별도의 plain `@theme {}` 블록**으로 추가(plain이라야 `--color-brand-green`이 `:root` 변수로 emit돼서 `--primary: var(--color-brand-green)` 참조가 작동), ⓑ 생성된 `:root`에서 `--primary`/`--primary-foreground`/`--background` **3줄만** 덮어쓰기, ⓒ `@theme inline`의 `--font-sans`(Geist)를 DESIGN 폴백 스택으로 교체 + 안 쓰는 geist `@import` 제거. 버튼 pill은 base 클래스의 `rounded-lg`→`rounded-full`(⚠ Tailwind v4에서 `rounded-full`은 `9999px`가 아니라 `calc(infinity*1px)`로 출력 — `border-radius:3.40282e38px`).

---

## 3. 페이지·라우트 구조

### 결정 D1 — 화면 구성 (✅확정)

**확정: 목록 + 에디터 + 로그(목록·상세), 실행은 에디터 안 Drawer.** 실행을 **Drawer(shadcn Sheet)** 로 시작하면, 입력을 넣고 실행하는 동안 **바로 옆 캔버스에서 노드가 `running→done`으로 빛나는** 모니터링이 자연스럽다(Architecture의 "시각적으로 실행·모니터링" 목표에 부합). 페이지 이동이 없어 실행 중 상태를 넘길 필요도 없다.
끝난 실행을 **다시 들여다보거나(상세) 지난 실행을 훑어보는(목록)** 용도로 **로그 화면 2개**를 더한다(D5).

### 결정 D5 — 로그(실행 이력) 페이지 (✅확정: 백엔드에 목록 API 1개 추가)

| 선택지 | 방식 | 결정 |
| --- | --- | --- |
| **A. 백엔드 목록 API 추가** | `GET /api/runs` 작은 읽기 엔드포인트(§5-5) → 진짜 이력(공유·영구) | ✅ **채택** |
| B. localStorage 최근 실행 | 백엔드 0 변경, 이 브라우저 한정·캐시 지우면 소실 | — |
| C. 단건 페이지만 | 목록 없이 `/runs/:id`만 | — |

> **단건 결과 페이지(`/runs/:runId`)는 어느 방안이든 공통**이고 백엔드 변경 0(`GET /api/runs/{id}` 그대로). A는 거기에 **목록 화면(`/runs`)** 을 더하기 위해 백엔드에 **read-only 엔드포인트 1개**를 추가한다(Architecture Phase 7에 원래 계획돼 있던 것 — §5-5에 계약 명세). 재생(`/runs/{id}/logs`, 단계별 타임라인)은 여전히 향후 과제(§15).

### 라우트 정의 (react-router v7, `createBrowserRouter`)

```
/                     → PipelinesPage     (loader: 파이프라인 목록 GET /api/pipelines)
/editor/new           → EditorPage        (빈 캔버스: Input·Output 1개씩 미리 배치)
/editor/:pipelineId   → EditorPage        (loader: 단건 graph GET /api/pipelines/{id})
/runs                 → LogsPage          (loader: 실행 이력 GET /api/runs ★신규)
/runs/:runId          → RunDetailPage     (loader: 한 실행 GET /api/runs/{id})
```

> **loader 에러는 `errorElement`로 받는다(`useEffect` 0 유지)** — loader의 fetch가 404/네트워크로 throw하면 react-router가 가장 가까운 라우트의 `errorElement`를 대신 렌더한다. 루트에 공용 `<ErrorPage/>`(§4 `pages/ErrorPage.tsx`)를 하나 달아, `useRouteError()`로 받은 상태를 보여준다: **404**(없는 파이프라인/실행) → "찾을 수 없습니다" + 목록 링크, 그 외 → "잠시 후 다시 시도". try/catch·에러 state가 필요 없어 원칙 ②③을 지킨다.

> **상세 페이지는 Drawer와 같은 `RunView`를 재사용** — Drawer 속 실행 결과 렌더링을 `RunView` 컴포넌트로 빼두면, `/runs/:runId`는 그걸 전체화면으로 한 번 더 쓸 뿐이다(중복 0). 실행 직후 Drawer에서 "전체화면으로 보기" → `/runs/:runId`, 끝난 뒤엔 `/runs` 목록 → 행 클릭으로도 진입.

---

## 4. 폴더 구조 (Architecture §3의 `frontend/src/…`를 구체화)

```
frontend/src/
├─ main.tsx                  # RouterProvider + @xyflow/react CSS import
├─ router.tsx                # createBrowserRouter (loader/action 연결)
├─ index.css                 # @import tailwind + @theme(디자인 토큰)
│
├─ lib/
│  ├─ api.ts                 # axios 인스턴스 + 타입된 API 함수(listPipelines, startRun, ...)
│  ├─ types.ts               # 백엔드 계약을 옮긴 TS 타입(§5)
│  ├─ constants.ts           # MODEL_OPTIONS, INPUT_TYPES, NODE_DEFAULTS
│  ├─ routeData.ts           # ✅2단계 — 라우트 loader/action 로직(router.tsx가 import)
│  ├─ useRunPolling.ts       # 유일한 useEffect — 실행 폴링 훅(§9)
│  └─ utils.ts               # cn() + formatUtc() + toMessage()  (coerceInputs는 §9에서 추가)
│
├─ components/
│  ├─ Placeholder.tsx        # ✅2단계 — 에디터/로그/상세 라우트의 임시 자리표시자(3·10단계에 교체)
│  └─ ui/                    # shadcn 컴포넌트(자동 생성, 직접 거의 안 건드림)
│
├─ pages/
│  ├─ PipelinesPage.tsx      # 파이프라인 목록(§10)
│  ├─ EditorPage.tsx         # 에디터 셸: <ReactFlowProvider> + 3분할 레이아웃
│  ├─ LogsPage.tsx           # 실행 이력 테이블(§10-2, loader: GET /api/runs)
│  ├─ RunDetailPage.tsx      # 한 실행 전체화면(§9, RunView 재사용)
│  └─ ErrorPage.tsx          # loader 에러 공용 화면(errorElement — §3·§6)
│
├─ run/
│  └─ RunView.tsx            # 실행 결과 렌더(상태·총비용·노드별 결과) — Drawer와 상세가 공유
│
└─ editor/
   ├─ Palette.tsx            # 좌: 드래그 가능한 노드 목록(§7-1)
   ├─ Canvas.tsx             # 중: <ReactFlow> + onDrop/onConnect(§7-2)
   ├─ Toolbar.tsx            # 상단: 저장/실행(플레이그라운드)/뒤로(§7-5)
   ├─ Playground.tsx         # ✅7단계 — 실행 서랍("플레이그라운드"): 입력폼 + 실행/취소 + <RunView/>(§9). (설계 초안의 RunDrawer)
   ├─ nodeTypes.ts           # ⚠ 모듈 스코프 상수(§13) — { input, agent, output }
   ├─ nodes/                 # 캔버스에 그려지는 커스텀 노드(§7-3)
   │  ├─ InputNode.tsx
   │  ├─ AgentNode.tsx
   │  ├─ OutputNode.tsx
   │  └─ NodeShell.tsx       # 공통 껍데기(제목+상태뱃지+핸들) — 3노드가 재사용
   └─ panels/                # 우 속성 패널 폼(§8)
      ├─ PropertyPanel.tsx   # 선택 노드 타입에 따라 아래 폼 중 하나를 렌더
      ├─ InputPanel.tsx      # inputSchema 빌더 + sampleInputs
      ├─ AgentPanel.tsx      # label/model/prompt/outputSchema/...
      └─ OutputPanel.tsx     # (거의 비어 있음 — 설명만)
```

---

## 5. 백엔드 계약 → 프론트 매핑 (★ 가장 중요)

> 백엔드 코드(`models.py`·`schemas.py`·`runs.py`·`pipelines.py`·`graph.py`·`executor.py`·`agent_factory.py`)를 직접 읽고 **교차 검증까지 마친** 실제 필드명 그대로다. 프론트는 이 모양을 바꾸지 않는다.

### 5-1. API 표

> 모두 **백엔드 구현·테스트 완료**(✅). 마지막 `GET /api/runs`는 D5로 이번에 추가한 것(§5-5).

| 메서드 | 경로 | 요청 바디 | 응답 | 쓰는 곳 |
| --- | --- | --- | --- | --- |
| GET | `/api/pipelines` | — | `PipelineSummary[]` (graph 없음) | 목록 loader |
| POST | `/api/pipelines` | `{name, description?, graph}` | `PipelineResponse` (201) | "새로 저장" |
| GET | `/api/pipelines/{id}` | — | `PipelineResponse` (graph 포함) | 에디터 loader |
| PUT | `/api/pipelines/{id}` | `{name?, description?, graph?}` | `PipelineResponse` | "저장"(덮어쓰기) |
| DELETE | `/api/pipelines/{id}` | — | 204 (soft delete) | 목록 삭제 |
| POST | `/api/runs/start` | `{pipeline_id, inputs}` | `{run_id}` | Run 시작 |
| GET | `/api/runs/{id}?since=<seq>` | — | `RunStatusResponse` | 폴링(§9) + 상세 페이지 |
| POST | `/api/runs/{id}/cancel` | — | `{cancelled: boolean}` | 실행 취소 |
| GET | `/api/runs?pipeline_id=<id>` ✅(D5 신규) | — | `RunSummary[]` | 로그 목록 loader(§5-5) |

- **axios 인스턴스**(`lib/api.ts`): `baseURL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"`(빈 문자열도 기본값으로 떨어지게 `??`가 아니라 `||`). 응답 인터셉터로 `res.data`만 언래핑 → API 함수는 본문 타입을 그대로 반환(`as unknown as`는 단일 `request<T>` 헬퍼 한 곳에 격리).
- 실패 코드: 파이프라인 없음 → **404**, 그래프 구조/입력 위반 → **422**(`detail`에 한국어 메시지). 프론트는 `detail`을 토스트로 그대로 띄운다.
  - ⚠ **`detail` 모양이 2가지**: 우리 핸들러가 던지는 404/422는 `{detail: "문자열"}`, FastAPI가 바디 검증으로 던지는 422는 `{detail: [{loc,msg,type}]}`(배열). 토스트 헬퍼에서 문자열/배열을 모두 처리.
- ⚠ **시각은 타임존 없는 UTC** — `created_at`·`updated_at` 등은 `"2026-06-06T00:00:00"`처럼 **끝에 `Z`/오프셋이 없다**. `new Date(s)`는 이를 **로컬 시각으로** 오해하니, 표시 전 `new Date(s + "Z")`로 UTC임을 명시(작은 `formatUtc()` 헬퍼를 `lib/utils.ts`에 둔다).
- CORS: 백엔드는 `http://localhost:5173`(Vite 기본)만 허용. 포트가 다르면 백엔드 `.env`의 `FRONTEND_ORIGIN`을 맞춘다.

### 5-2. TS 타입 (`lib/types.ts` — 백엔드 schemas.py·models.py를 그대로 옮김)

```ts
// ── 그래프(React Flow toObject()) ─────────────────────────────
export type NodeType = "input" | "agent" | "output";

// 입력 양식 한 칸 (Architecture §4 — inputSchema)
export type InputType = "text" | "paragraph" | "number" | "boolean" | "json";
export interface InputField { id: string; label: string; type: InputType; required: boolean; }

// 노드별 data 모양(백엔드가 읽는 키 그대로 — §8에서 상세)
export interface InputNodeData  { inputSchema: InputField[]; sampleInputs: Record<string, unknown>; status?: NodeStatus; output?: unknown; }
export interface AgentNodeData  { label: string; model: string; systemPrompt?: string; userPrompt?: string; outputSchema?: object | null; retries?: number; fieldId?: string; status?: NodeStatus; output?: unknown; }
export interface OutputNodeData { status?: NodeStatus; output?: unknown; }

// ── Pipeline CRUD ─────────────────────────────────────────────
export interface PipelineSummary { id: number; name: string; description: string | null; created_at: string; updated_at: string; }
export interface PipelineResponse extends PipelineSummary { graph: ReactFlowGraph | null; } // graph = {nodes, edges, viewport}

// ── Run / 폴링 ────────────────────────────────────────────────
export type RunStatus = "running" | "done" | "error";   // ⚠ "cancelled" 없음 — 취소/타임아웃도 "error"로 마감(아래)
export type NodeStatus = "running" | "done" | "error";  // 노드 1개의 상태

export interface NodeState {           // 폴링 응답의 노드 1개 (LogEvent.data를 펼친 모양)
  status: NodeStatus;
  output?: unknown;       // done일 때만(Agent=dict|str, Output=집계dict, Input=null)
  tokens?: number;        // done(Agent)일 때
  cost?: number;
  duration_ms?: number;
  attempts?: number;
  message?: string;       // error일 때 실패 사유
}

// final_result는 status에 따라 의미가 다르다(⚠ 오버로드):
//  - status==="done"  → Output 집계: { [agentLabel]: <agent 출력(dict 또는 string)> }
//                       ⚠ Output 노드에 '직접 연결된' Agent만 포함(중간 Agent는 빠짐 — graph.py)
//  - status==="error" → 부분 실패: { partial: { [node_id]: 출력 }, failed_node: string | null }
//  - status==="running" → null
export type RunSuccessResult = Record<string, unknown>;
export interface RunFailureResult { partial: Record<string, unknown>; failed_node: string | null; }

export interface RunStatusResponse {
  run_id: number;
  status: RunStatus;
  final_result: RunSuccessResult | RunFailureResult | null;  // status로 분기해서 읽는다(위 주석)
  error: string | null;              // 실패 사유 문자열(취소·타임아웃·예외 — 아래 §9에서 구분)
  total_tokens: number;
  total_cost: number;
  nodes: Record<string, NodeState>;  // { node_id: NodeState } — since 이후 바뀐 노드만(없으면 전체)
  cursor: number;                    // 다음 폴링의 since로 그대로 넘긴다
}

// ── 로그 목록(★신규 GET /api/runs) ──────────────────────────
export interface RunSummary {        // 실행 1건 요약(노드별 결과는 없음 — 가벼운 목록용)
  id: number;
  pipeline_id: number;
  pipeline_name: string;             // 표시용(서버가 Pipeline join으로 채움, 삭제된 파이프라인도 보존)
  status: RunStatus;
  created_at: string;                // naive UTC(§5-1 시각 주의)
  finished_at: string | null;
  total_tokens: number;
  total_cost: number;
}
```

> **런타임 필드 주의(§13과 연결)** — `status`·`output`은 **실행 중에만** 폴링으로 채우는 값이다. 파이프라인을 **저장할 때(`toObject()`)는 이 둘을 빼고** 저장한다(영속 그래프엔 "설계"만, 실행 상태의 진실원천은 백엔드 LogEvent). 저장 직전 노드 data에서 `status`/`output`을 지우는 헬퍼를 둔다.

### 5-3. 폴링 계약(증분) — 동작 한눈에

1. Run 시작: `POST /api/runs/start` → `{ run_id }`.
2. 첫 폴링: `GET /api/runs/{id}` (since 없음=`-1`) → **모든 노드** 상태 + `cursor`.
3. 이후 폴링: `GET /api/runs/{id}?since={직전 cursor}` → **바뀐 노드만** + 새 `cursor`.
4. 클라는 받은 `cursor`를 **다음 since로 그대로** 넘긴다. 바뀐 노드만 `updateNodeData(node_id, nodeState)`로 캔버스에 반영.
5. **멈추는 조건**: 최상위 `status`가 `"done"` 또는 `"error"`면 폴링 종료. `done`이면 `final_result`를 Drawer에 표시.

### 5-4. 모델 선택지 & 입력 타입 (`lib/constants.ts`)

```ts
// agent_factory: bare "openai:"는 거부. "openai-chat:"/"openai-responses:" 또는 "anthropic:"만.
export const MODEL_OPTIONS = [
  { value: "anthropic:claude-sonnet-4-6", label: "Claude Sonnet 4.6 (기본·균형)" },
  { value: "anthropic:claude-opus-4-8",   label: "Claude Opus 4.8 (고성능)" },
  { value: "anthropic:claude-haiku-4-5",  label: "Claude Haiku 4.5 (빠름·저렴)" },
  { value: "openai-chat:gpt-4o",          label: "OpenAI GPT-4o" },
];

export const INPUT_TYPES = [            // graph.py ALLOWED_INPUT_TYPES와 1:1
  { value: "text",      label: "한 줄 텍스트" },
  { value: "paragraph", label: "여러 줄 텍스트" },
  { value: "number",    label: "숫자" },
  { value: "boolean",   label: "예/아니오" },
  { value: "json",      label: "JSON(자유 형식)" },
];
```

### 5-5. ✅ 백엔드 추가 완료 — `GET /api/runs` (로그 목록용, read-only)

> 프론트가 의존하는 **유일한 백엔드 변경**. 기존 `GET /api/pipelines`(목록) 패턴을 그대로 본떠 작고 안전하게 추가했다 — 실행 로직·5가지 불변식(Architecture §2)은 안 건드림. **구현·테스트 완료**(`test_api_runs.py` 3개: 목록·필터 / 소프트삭제 이력 보존 / 최신순 정렬, 전체 54개 통과).

**계약**
- 경로: `GET /api/runs` · 쿼리 `pipeline_id: int | None`(없으면 전체, 있으면 그 파이프라인 실행만).
- 정렬: `created_at DESC`(최신 실행 먼저).
- 응답: `list[RunSummary]`(§5-2) — `id, pipeline_id, pipeline_name, status, created_at, finished_at, total_tokens, total_cost`. **노드별 상세는 안 넣는다**(목록은 가볍게; 상세는 `GET /api/runs/{id}`).

**구현 메모(백엔드, 약 15줄)**
- `app/schemas.py`에 `RunSummary`(BaseModel, `ConfigDict(from_attributes=True)`) 추가.
- `app/runs.py`에 핸들러 추가 — `Run`과 `Pipeline`을 **join**해 `Pipeline.name.label("pipeline_name")`을 함께 select(이름 표시용). 소프트 삭제된 파이프라인의 실행도 **이력 보존 차원에서 포함**(Run FK가 살아 있으니 join 성립).
  ```python
  # app/runs.py — 기존 GET /{run_id} 위/아래에 형제로 추가
  @router.get("", response_model=list[RunSummary])
  def list_runs(pipeline_id: int | None = None) -> list[RunSummary]:
      with Session(engine) as s:
          stmt = (
              select(
                  Run.id, Run.pipeline_id, Pipeline.name.label("pipeline_name"),
                  Run.status, Run.created_at, Run.finished_at,
                  Run.total_tokens, Run.total_cost,
              )
              .join(Pipeline, Run.pipeline_id == Pipeline.id)
              .order_by(Run.created_at.desc())
          )
          if pipeline_id is not None:
              stmt = stmt.where(Run.pipeline_id == pipeline_id)
          return [RunSummary.model_validate(r) for r in s.exec(stmt).all()]
  ```
  > ⚠ **라우트 순서 주의**: `@router.get("")`(목록)는 `@router.get("/{run_id}")`(단건)보다 **먼저** 선언해야 `/api/runs`가 `/{run_id}`로 잘못 매칭되지 않는다. (FastAPI는 등록 순서로 매칭.)
- 테스트: `tests/test_api_runs.py`에 "실행 N건 → 목록 N건 반환 + `pipeline_id` 필터" 케이스 1~2개.

> 재생(`GET /api/runs/{id}/logs`, seq 순 단계별 타임라인)은 이번엔 **안 한다** — 상세 페이지는 `GET /api/runs/{id}`의 "최종 상태"로 충분하고, 타임라인이 필요해지면 그때 추가(§15).

---

## 6. 상태 관리 전략 (상태·`useEffect` 최소화)

### 결정 D2 — 서버 데이터를 어떻게 불러올까 (✅확정: react-router loader/action)

**확정: A(loader/action).** 새 의존성이 없고, "데이터 로딩 때문에 `useEffect`를 쓰는" 입문자의 가장 흔한 패턴을 **아예 제거**한다. (대안 B=TanStack Query는 새 의존성·개념 추가라 과함, C=`useEffect`+`useState`는 보일러플레이트가 많아 원칙 ②③ 위반.)

```ts
// router.tsx (발췌) — 4개 화면 모두 loader로 데이터 선행 로딩.
// 한 루트 라우트가 errorElement를 들고, 자식들의 loader 에러를 모두 공용 화면으로 받는다(§3).
const router = createBrowserRouter([{
  errorElement: <ErrorPage />,                 // ★ 자식 loader가 throw하면(404·네트워크) 여기로
  children: [
    { path: "/",                   element: <PipelinesPage />, loader: () => api.listPipelines() },
    { path: "/editor/new",         element: <EditorPage /> },                                    // 빈 캔버스(로더 없음)
    { path: "/editor/:pipelineId", element: <EditorPage />,
      loader: ({ params }) => api.getPipeline(Number(params.pipelineId)) },
    { path: "/runs",               element: <LogsPage />,      loader: () => api.listRuns() },    // ★신규
    { path: "/runs/:runId",        element: <RunDetailPage />,
      loader: ({ params }) => api.getRun(Number(params.runId)) },  // GET /api/runs/{id} (since 없이 전체)
  ],
}]);
```

컴포넌트는 `const data = useLoaderData()` 한 줄로 데이터를 받는다 — fetch도, `useEffect`도, 로딩 state도 없다.
(저장·삭제 같은 변경은 `action` + `useFetcher`/`Form`으로 처리해 역시 `useEffect`를 피한다.)

> ✅ **실제 구현(2단계)**: 위 sketch의 loader/action은 실제로는 **`lib/routeData.ts`**에 정의하고 router.tsx는 그걸 **import해 연결만** 한다(순수 라우트 지도). 이유 ⓐ react-refresh 규칙("한 파일은 컴포넌트만 export") ⓑ 배선과 로직 분리. 6단계 저장 action·10단계 로그 loader도 `routeData.ts`에 추가한다. 숫자가 아닌 `:id`(예: `/editor/abc`)는 `routeData`의 `numericParam`이 404로 막는다.

### 직접 드는 상태는 이 3덩어리뿐

| 상태 | 어디서 | 왜 필요 |
| --- | --- | --- |
| `nodes`, `edges` | `useNodesState`/`useEdgesState`(React Flow 제공) | 캔버스는 사용자가 실시간 편집 → 클라 상태가 진실원천 |
| `selectedNodeId` | `useState<string \| null>` | 우 패널이 "지금 어떤 노드를 편집 중"인지 |
| 실행 상태 | `useRunPolling`(내부 `useState` + 1 `useEffect`) | 폴링 결과(노드별 상태·final_result) |

> **파생값은 상태로 안 둔다** — 예: "선택된 노드 객체"는 `nodes.find(n => n.id === selectedNodeId)`로 **계산**한다(별도 state ❌). "Agent label 중복 여부"도 `nodes`에서 그때그때 계산. 상태가 적을수록 동기화 버그가 없다(원칙 ②).

---

## 7. 에디터 화면 상세

레이아웃: `EditorPage`가 `<ReactFlowProvider>`로 전체를 감싸고(훅 사용 필수, §13), 그 안에 `Toolbar`(상단) + `Palette`(좌) + `Canvas`(중) + `PropertyPanel`(우).

### 7-1. Palette (좌) — 노드 서랍

- Input·Agent·Output 3종을 **드래그 가능한 카드**로 나열(shadcn Card + 아이콘). HTML Drag&Drop 사용.
- `onDragStart`에서 `event.dataTransfer.setData("application/reactflow", nodeType)`.
- **Input/Output 제한**: 파이프당 1개 규칙(§11)이라, 캔버스에 이미 있으면 해당 팔레트 항목을 **비활성(disabled)** 처리 → 사용자가 2개 만드는 실수를 사전 차단.

### 7-2. Canvas (중) — `<ReactFlow>`

- `nodes`/`edges` + `onNodesChange`/`onEdgesChange`(React Flow 훅), `onConnect`로 엣지 추가.
- `onDrop`: `screenToFlowPosition`으로 드롭 좌표 변환 → 그 타입의 새 노드를 기본 data와 함께 추가(§13: 위치 계산은 반드시 이 함수).
- `onNodeClick`: `setSelectedNodeId(node.id)` → 우 패널 열림.
- `isValidConnection`: 연결 가드(§11) — 자기 자신/역방향(사이클) 연결 방지.
- 부속: `<Background />`, `<Controls />`, `<MiniMap />`(선택). 캔버스 배경은 `--color-surface`.

> ✅ **실제 구현(4단계 — 설계와 달라진 점)**: ⓐ **상태 소유 = `EditorPage`**, `Canvas`는 props만 받는 **컨트롤드 표면**(내부 `useNodesState`/`useEdgesState` 제거). 3단계 메모의 "Canvas 내부 보유 → 5·6단계 끌어올림"을 **4단계로 앞당김**(팔레트가 노드 개수를·우 패널이 `selectedNodeId`를 알아야 해서). 한때 `EditorShell`로 한 겹 더 나눴으나 그 훅들엔 Provider가 불필요(`useReactFlow`는 Canvas에만) → **다시 EditorPage로 합침**(Provider는 Canvas를 감싸는 JSX만). ⓑ **`NODE_META`**(`lib/constants.ts`)에 노드별 `{label, icon, single}`을 모아 **팔레트·커스텀 노드 3종·기본 data가 공유**(라벨/아이콘/단일제한 1곳). DnD MIME도 공유 상수 **`RF_DRAG_MIME`**. ⓒ **`createNode(type, position)`** 팩토리(seed·드롭 공유) — id=`crypto.randomUUID?.() ?? 시각+난수`(보안 컨텍스트 밖 폴백), switch `default: throw`로 미지원 타입 방어. seed는 **`useState` 게으른 초기화**로 마운트마다 새 id(모듈 상수 고정 회피). ⓓ `isValidConnection`=RF 공식 prevent-cycles(`getOutgoers` DFS)+`getNodes()/getEdges()` 최신 읽기. ⓔ **선택 해제**: `onPaneClick`(빈 곳)·`onNodesDelete`(삭제 시 죽은 `selectedNodeId` 정리). ⓕ DnD는 `dataTransfer.setData`(데스크톱 전제 §13).

### 7-3. 커스텀 노드 (`nodes/`) — `NodeShell` 재사용

3종 모두 같은 껍데기(`NodeShell`)를 쓰고 내용만 다르게 → 코드 중복 제거(원칙 ①).

`NodeShell` 구성(shadcn Card 기반):
- 상단: 노드 종류 아이콘 + **제목**(Input="입력" / Agent=`data.label` / Output="결과").
- 우상단: **상태 뱃지**(`status` → 색): `idle`(회색) / `running`(주황, 점멸) / `done`(초록) / `error`(분홍·빨강). shadcn Badge.
- 핸들(연결점): React Flow `<Handle>`.
  - Input: 출력 핸들만(아래/오른쪽, `type="source"`).
  - Agent: 입력 1(`type="target"`) + 출력 1(`type="source"`).
  - Output: 입력 핸들만(`type="target"`).
- 노드 본체는 **요약만** 보여준다(예: Agent는 모델명·"출력: 스키마/텍스트"). 자세한 편집은 우 패널에서. → 캔버스가 깔끔.

> ⚠ 노드 안에 `<input>`/`<textarea>`를 두면 **`className="nodrag"`** 필수(없으면 글자 입력 중 노드가 끌려감 — §13). MVP는 노드 본체에 입력칸을 두지 않고 우 패널로 몰아 이 문제를 원천 회피.

> ✅ **실제 구현(3단계)** — ⓐ `lib/types.ts`의 `*NodeData` 3종을 **`interface`→`type`**로 변경: RF v12 `Node<Data, _>`가 data에 `Record<string,unknown>` 만족을 요구하는데 `interface`는 암시적 인덱스 시그니처가 없어 불충족(공식 TS 가이드도 `type` 권장). ⓑ ⚠ **이름 충돌 함정**: 노드 타입명 `input`/`output`이 React Flow **내장 노드 타입**과 같아, 기본 노드 박스 CSS(`.react-flow__node-input` 등 — 검은 테두리·150px·가운데정렬·선택 그림자)가 우리 `NodeShell`(Card) 뒤에 같이 그려진다(이중 박스·핸들 어긋남). → `index.css`에서 해당 클래스를 `!important`로 무력화해 **Card 자체가 노드**가 되게 함(핸들이 카드 가장자리에 정렬). `style.css`가 `index.css`보다 늦게 import돼 우선순위가 높으므로 `!important` 필요. ⓒ 핸들은 inline `style`로 기본(작은 회색 점)보다 크게 + 연한 초록 점으로(눈에 띄게). ⓓ 상태 뱃지: `idle`은 `NodeStatus`(계약)에 없으므로 `status===undefined`를 idle로 폴백(계약 타입은 불변). ⓔ 기본 노드 data는 `constants.ts`의 `NODE_DEFAULTS`를 **팩토리 함수**(`NODE_DEFAULTS.input()`)로 두어 호출마다 새 객체 반환(공유 참조 오염 방지). ⓕ Canvas가 `nodes`/`edges` 상태를 내부 보유(5·6단계에서 EditorPage로 끌어올림 예정), `/editor/:pipelineId`는 6단계까지 Placeholder 유지.

### 7-4. PropertyPanel (우) — §8에서 폼 상세

선택된 노드의 `type`에 따라 `InputPanel`/`AgentPanel`/`OutputPanel` 중 하나를 렌더. 선택 노드가 없으면 안내 문구.

### 7-5. Toolbar (상단)

- **이름**(shadcn Input, inline 편집) + **설명**(선택).
- **저장**: `/editor/new`면 `POST`(생성 후 `/editor/{새 id}`로 이동), 기존이면 `PUT`. 저장 시 `toObject()` → `status`/`output` 제거 → 전송. 성공/실패는 **Sonner 토스트**.
- **실행(Run)**: Playground(실행 서랍) 열기(§9).
- **뒤로**: 목록(`/`)으로.

### 결정 D3 — 저장: 수동 버튼 vs 자동 저장

| 선택지 | 장점 | 단점 |
| --- | --- | --- |
| **A. 수동 "저장" 버튼** ✅추천 | 언제 저장됐는지 명확. 구현 단순(상태·디바운스 불필요) | 사용자가 저장을 깜빡할 수 있음(→ 떠날 때 "저장 안 됨" 경고로 보완) |
| B. 자동 저장(디바운스) | 깜빡임 없음 | 매 편집마다 PUT = 타이머/디바운스 상태 필요(원칙 ②③에 역행), "초안" 저장이 잦음 |

**추천: A.** 미니멀 원칙에 맞고, 백엔드도 "느슨한 저장(미완성 초안 허용)"이라 수동 저장으로 충분.

---

## 8. 노드별 PropertyPanel 폼 명세 (node.data 키 → shadcn 컨트롤)

> 편집은 React Flow의 **`updateNodeData(nodeId, partial)`** 로만 한다(`node.data` 직접 변경 ❌ — §13).
> 아래 키는 **백엔드가 실제로 읽는 키**(agent_factory.py·graph.py에서 확인). 추가하거나 이름을 바꾸지 않는다.

### 8-1. InputPanel — `data.inputSchema` + `data.sampleInputs`

**입력 양식 빌더**(`inputSchema: InputField[]`): 칸을 추가/삭제하는 리스트.
- 각 행: **label**(Input) · **type**(Select=INPUT_TYPES) · **required**(Switch) · **삭제** 버튼.
- `id`는 자동 생성(예: `field_1`, 또는 label을 슬러그화). 백엔드는 `id`를 inputs의 키로 쓰므로 **고유·안정**해야 한다 → 한 번 만들면 id는 유지(label만 바꿔도 id 불변).
- "+ 칸 추가" 버튼(shadcn Button).

**샘플 입력**(`sampleInputs: {fieldId: value}`, 선택): 각 필드 타입에 맞는 컨트롤(text→Input, paragraph→Textarea, number→number Input, boolean→Switch, json→Textarea). 플레이그라운드 기본값으로 쓰임(실행 시 실제 입력이 덮어씀). **저장 값도 타입을 맞춰 둔다**(number는 숫자, json은 parse된 객체) — 실행 입력과 같은 `coerceInputs` 규칙(§9-①). 그래야 샘플만으로 실행해도 422가 안 난다.

> ⚠ **구현 순서**: 샘플 입력 *편집 UI*는 **7단계**에서 실행 입력 폼과 함께 만든다(타입별 컨트롤·`coerceInputs`를 한 번만 — 중복 제거). 5단계 InputPanel은 **양식 빌더(`inputSchema`)까지**, `sampleInputs`는 기본값 `{}`로만 둔다.

> **질문지 = 한 인스턴스**(Architecture §4). 이 빌더로 `[{id:"q1", label:"사고 일시는?", type:"paragraph", required:true}]`를 만들면 그게 "질문지"다. 프론트도 "질문지"라는 특수 개념을 만들지 않는다.

### 8-2. AgentPanel — 시스템의 핵심

| data 키 | 컨트롤 | 필수 | 비고 |
| --- | --- | --- | --- |
| `label` | Input | ✅ | fan-in 식별 키 → **고유해야 함**(중복 시 실행 422). 패널에서 중복이면 빨간 안내(§11) |
| `model` | **Select**(MODEL_OPTIONS) | ✅ | 비면 실행 422. 기본값 `anthropic:claude-sonnet-4-6` |
| `systemPrompt` | Textarea | 권장 | 역할/지시("무엇을 하라"). 출력 스키마의 설명으로도 쓰임 |
| `userPrompt` | Textarea | 선택 | 비우면 백엔드 기본 트리거 문구 사용 |
| `outputSchema` | **JSON Textarea**(검증) | 선택 | 비우면 순수 텍스트 출력. 채우면 구조화 출력(§아래) |
| `retries` | number Input | 선택 | 기본 1. 출력 검증 실패 시 재시도 횟수 |
| `fieldId` | **Select**(Input 필드 목록 + "전체") | 선택 | 이 노드가 **특정 입력 칸 하나에만** 집중(갈래 파이프의 핵심). ⚠ 가리키던 입력 칸/Input 노드가 삭제되면 이 `fieldId`를 "전체"(`undefined`)로 **자동 정리** — 안 하면 백엔드가 그 필드를 못 찾아 에이전트를 **빈 입력**으로 돌린다(`agent_factory`가 매칭 0개로 필터). graph.py는 `fieldId` 존재를 검증하지 않으므로 프론트가 정리해야 한다 |

#### 결정 D4 — `outputSchema` 입력 방식

| 선택지 | 장점 | 단점 |
| --- | --- | --- |
| **A. JSON 직접 입력(Textarea) + 실시간 검증** ✅추천(MVP) | 구현 단순. 백엔드가 받는 형식 그대로. 자유도 100% | JSON을 손으로 써야 함(개발자엔 OK, 비개발자엔 다소 부담) |
| B. 비주얼 스키마 빌더(필드 추가 UI) | 비개발자 친화 | 구현 복잡(중첩·배열 지원이 까다로움) — 별도 Phase로 |

**추천: A(MVP) → B(나중).** 지금은 JSON Textarea + "유효한 JSON인지" 즉시 검증 + 자주 쓰는 **프리셋 버튼**(예: "재질문 생성", "정보 추출", "충분성 검토" — Architecture §4의 3가지 예시 스키마를 그대로 채워줌)으로 비개발자 부담을 줄인다.

```jsonc
// "재질문 생성" 프리셋 예시(Architecture §4)
{ "type": "object",
  "properties": { "missing_info": {"type":"string"}, "followup_questions": {"type":"array","items":{"type":"string"}} },
  "required": ["missing_info", "followup_questions"] }
```

> 백엔드 규칙(agent_factory): `outputSchema` 최상위 `type`은 반드시 `"object"`. 패널에서 이를 미리 검사해 친절히 안내.

### 8-3. OutputPanel

- 설정할 게 거의 없다(Output은 **직접 연결된** 상류 Agent 출력만 `{label: output}`로 자동 집계 — graph.py `gather_upstream_outputs`). 패널엔 **설명만**: "이 노드는 **여기에 직접 연결된** 에이전트들의 결과를 한데 모읍니다(중간 단계 결과는 캔버스에서 노드별로 확인). 실행 결과는 Run 서랍에서 확인하세요."

---

## 9. 실행(Run) UX — Playground(실행 서랍) + 폴링 + RunView

shadcn **Sheet**(오른쪽 서랍)로 구현. 캔버스는 그대로 보이게(노드가 빛나는 걸 봐야 하므로 서랍은 화면 일부만 덮음).

> **결과 렌더는 `RunView` 한 컴포넌트로** — "run 1건의 상태·총비용·노드별 결과·final_result"를 그리는 부분을 `run/RunView.tsx`로 빼서 **Drawer와 실행 상세 페이지(`/runs/:runId`)가 똑같이 재사용**한다(중복 0). 입력은 `RunStatusResponse` 하나. Drawer는 여기에 "입력 폼 + 실행/취소 버튼"만 덧붙인 껍데기다.

### 흐름

1. **입력 폼(자동 생성)** — Input 노드의 `inputSchema`로 폼을 만든다(타입별 컨트롤은 §8-1과 동일). 샘플값이 있으면 미리 채움.
   - ⚠ **전송 전 타입 변환 필수** — HTML 입력은 전부 **문자열**이라 그대로 보내면 백엔드 jsonschema 검증이 422로 막는다(예: `number` 필드의 `"5"`는 `{"type":"number"}` 불통과 — graph.py `validate_inputs`). 그래서 `start` 직전 각 값을 필드 타입에 맞게 바꾼다: `number`→`Number()`, `boolean`→Switch의 불리언 그대로, `json`→**`JSON.parse()`**(실패하면 "올바른 JSON이 아닙니다" 안내 후 전송 막기), `text`/`paragraph`→문자열 그대로. 작은 `coerceInputs(schema, raw)` 헬퍼를 `lib/utils.ts`에 둔다.
2. **실행 버튼** → `POST /api/runs/start { pipeline_id, inputs }`.
   - 저장 안 된 새 파이프라인이면 "먼저 저장하세요" 안내(실행은 저장된 `pipeline_id` 필요).
   - 422면 `detail`(예: "입력이 양식과 맞지 않습니다 …")을 폼 위에 그대로 표시.
3. **폴링 시작**(`useRunPolling(run_id, onDelta)`) — 훅이 **델타(바뀐 노드만)를 내부에서 누적**해 `run.nodes`를 *항상 전체*로 유지한다(아래 훅 코드의 누적 한 줄). 그래서 두 소비자가 각자 깔끔히 동작한다:
   - **캔버스 glow** — 훅이 이번 틱 델타(`data.nodes`)를 `onDelta` 콜백으로 넘기고, 호출부는 그 **바뀐 노드만** `updateNodeData`로 반영(노드가 `running→done`으로 색 변함, 전체 `setNodes` ❌ — §13).
   - **`RunView`의 노드별 결과** — 누적된 `run.nodes`(*전체*)를 읽어 그린다. 그래서 **Drawer(델타 폴링)·상세 페이지(전체 1회 로드) 양쪽에서 똑같이 동작**한다(중복 0). 외부에 별도 누적 state를 두지 않는다 — 누적은 훅 내부 한 곳뿐(상태 최소화 원칙 ②).
4. **완료** — `final_result`는 `status`로 분기해서 읽는다(§5-2 오버로드):
   - `status==="done"` → `final_result`는 `{라벨: 결과}` — **Output 노드에 직접 연결된 Agent만** 라벨 키로 집계된다(graph.py `gather_upstream_outputs`: Output의 직속 상류만). 중간 Agent는 여기 안 나온다(노드별 결과는 캔버스/`run.nodes`로 확인). 라벨별 결과 카드로 표시(각 값은 **dict 또는 문자열** 둘 다 올 수 있으니 분기 렌더).
   - `status==="error"` → `final_result`는 `{partial, failed_node}`. `error` 메시지 + "**`failed_node`에서 멈춤**" + 그때까지의 `partial` 결과를 보여준다.
5. **취소 버튼**: `POST /api/runs/{id}/cancel` → `{cancelled}`. ⚠ **취소는 즉시 상태를 안 바꾼다** — 폴링을 계속해서 run이 `status==="error"`(취소 사유 `error: "실행이 취소되었습니다."`)로 마감되는 걸 확인. (백엔드엔 "cancelled" 상태가 없다 — 취소·타임아웃·예외 모두 `error`이고, `error` 문자열로만 구분.)
6. 상단에 **합계**: `total_tokens`·`total_cost`(항상 존재, 실행 중 누적 — 노드 합을 직접 구하지 말고 이 값을 쓴다).
7. **전체화면으로 보기**: 서랍 안 링크 → `/runs/:runId`(같은 `RunView`를 전체화면으로). 끝난 실행을 나중에 다시 보거나 공유할 때 URL 그대로 쓴다.

> **상세 페이지(`/runs/:runId`)는 폴링 불필요(보통)** — loader가 `GET /api/runs/{id}`로 한 번 불러(since 없이 **전체 노드**) `RunView`에 그대로 넘긴다. 단, 아직 `running`인 run을 상세에서 열었다면 그때만 `useRunPolling(runId)`을 재사용해 끝까지 따라가면 된다(`onDelta` 없이 호출 → 캔버스 glow만 빠지고 누적된 `run.nodes`로 결과는 정상 갱신, 새 코드 0).

### 유일한 `useEffect` — `useRunPolling`

```ts
// lib/useRunPolling.ts — 이 파일이 프로젝트의 '유일한' setInterval/useEffect
// onDelta: 이번 틱에 '바뀐 노드만'(델타)을 받아 캔버스에 반영하는 콜백(에디터에서만 전달).
//          상세 페이지처럼 캔버스가 없으면 안 넘기면 된다(= glow 없이 결과만).
export function useRunPolling(
  runId: number | null,
  onDelta?: (nodes: Record<string, NodeState>) => void,
) {
  const [run, setRun] = useState<RunStatusResponse | null>(null);

  useEffect(() => {
    if (runId === null) return;
    let cursor = -1;
    let alive = true;

    const tick = async () => {
      const data = await api.getRun(runId, cursor);  // GET /api/runs/{id}?since=cursor
      if (!alive) return;
      cursor = data.cursor;                          // 받은 cursor를 다음 since로
      onDelta?.(data.nodes);                         // 캔버스: 바뀐 노드만 updateNodeData(전체 setNodes ❌)
      // 델타를 누적해 run.nodes를 '항상 전체'로 유지 → RunView가 Drawer(델타)·상세(전체 1회) 양쪽에서 동일 동작.
      setRun(prev => ({ ...data, nodes: { ...(prev?.nodes ?? {}), ...data.nodes } }));
      // 종료 상태면 더 안 부른다
      if (data.status === "done" || data.status === "error") clearInterval(timer);
    };

    const timer = setInterval(tick, 1000);
    tick();                                          // 즉시 1회
    return () => { alive = false; clearInterval(timer); };
  }, [runId]);  // onDelta는 stable한 updateNodeData만 부르므로 deps 제외(매 렌더 새 함수여도 재구독 불필요)

  return run;  // run.nodes = 누적된 '전체'(RunView용) · 캔버스 glow는 onDelta로 처리
}
```

> 캔버스 반영은 호출부(Playground)가 `onDelta`로 넘긴다. 콜백이 받는 `nodes`는 **이번 틱에 바뀐 노드만**이라 자연히 "변한 노드만 갱신"이 된다. ⚠ **구현은 `updateNodeData` 대신 EditorPage의 함수형 `setNodes`(`applyGlow`)** — `updateNodeData`는 `onNodesChange`(replace)를 호출해 그래프를 dirty로 만들기 때문(위 구현 메모). 함수형 set이 '변한 노드만' 패치하므로 §13의 "스냅샷 통째 교체 금지"도 지킨다. 상세 페이지는 `onDelta`를 안 넘겨 **결과만** 본다.

> **(나중) SSE 업그레이드** — Architecture대로, 타이핑 효과가 필요해지면 이 훅의 내부(폴링)만 SSE로 교체한다. 화면·계약은 그대로.

> ✅ **구현 메모(7단계 — 설계와 달라진 점)**:
> - **이름**: `RunDrawer` → **`Playground`**(버튼·제목 "플레이그라운드"). 실행 로직 이름(`run`/`runId`/`useRunPolling`/`RunView`/`api.startRun`)은 백엔드 "run"과 1:1이라 유지.
> - **비모달 서랍**: Sheet를 `modal={false}` + `showOverlay={false}`(shadcn `sheet.tsx`에 `showOverlay` prop 추가)로 둬 **캔버스가 흐려지지 않고** 노드 glow를 옆에서 본다. 바깥 클릭으론 안 닫힘(`onInteractOutside` preventDefault), **실행 중엔 닫기 차단**(`handleOpenChange`가 `running`이면 무시 + X 숨김).
> - **glow는 `updateNodeData`가 아니라 함수형 `setNodes`(`applyGlow`, EditorPage 소유)**: `updateNodeData`는 controlled 모드에서 `onNodesChange`(replace)를 호출해 그래프를 dirty로 만든다(실행만 해도 이탈 경고) → 함수형 set은 이를 안 거쳐 dirty 없이 '변한 노드만' 패치. 서랍 닫을 때 `clearGlow()`로 status/output을 비워 **편집 모드에선 뱃지가 사라진다**(뱃지는 실행 관련 상태가 있을 때만). 실행 중엔 노드 status에서 파생한 `displayEdges`로 **모든 엣지에 `animated`**(데이터 흐름 표시).
> - **폴링 에러 처리**: `tick`을 `try/catch/finally`로 — 실패 시 무한 재시도를 멈추고 `run`을 `error`로 마감(첫 틱 실패로 null이어도 `running`이 풀려 서랍이 닫힘) + `inflight` 가드로 중복 요청 방지 + 같은 `run_id`일 때만 이전 nodes 병합.
> - **공유/단순화**: 상태 뱃지 라벨·색은 `constants.ts`의 **`RUN_STATUS_META`**로 추출해 `NodeShell`·`RunView`가 공유. 입력 칸 컨트롤은 모듈 스코프 **`FieldControl`** 컴포넌트(remount 함정 회피). `coerceInputs`는 `lib/utils.ts`(평평한 `{values,errors}`).

---

## 10. 목록 화면들

### 10-1. 파이프라인 목록 (`PipelinesPage`, `/`)

- loader가 `GET /api/pipelines` → `PipelineSummary[]`.
- **카드 그리드**(DESIGN.md `card-base`, 3-up): 카드에 이름(heading-5)·설명(body-sm·steel)·수정일.
  - 클릭 → `/editor/{id}`.
  - 카드 우상단 메뉴(shadcn DropdownMenu): "삭제"(→ 확인 **AlertDialog** → 라우트 action이 `DELETE` → loader 자동 재검증으로 카드 사라짐). "복제"는 백엔드 API가 없어 보류. ✅2단계 구현.
- 우상단 **"+ 새 파이프라인"**(brand-green pill 버튼) → `/editor/new`. 옆에 **"로그"** 링크 → `/runs`.
- 비어 있으면 빈 상태 안내(첫 파이프라인 만들기 CTA).
- 상단 띠는 `teal-deep` 헤더(DESIGN.md hero-band 톤) — 제품 정체성.

### 10-2. 로그(실행 이력) 목록 (`LogsPage`, `/runs`) ★신규

- loader가 `GET /api/runs`(필요 시 `?pipeline_id=`) → `RunSummary[]`(§5-5).
- **테이블**(shadcn Table 또는 `comparison-table` 톤): 열 = 파이프라인명 · 상태(뱃지) · 시작시각 · 소요(끝-시작) · 토큰 · 비용.
  - **상태 뱃지**: `running`(주황·점멸) / `done`(초록) / `error`(분홍·빨강). §9의 상태색과 동일.
  - 시각은 `formatUtc()`로 표시(§5-1 UTC 주의).
  - 행 클릭 → `/runs/:runId`(상세, `RunView`).
- 에디터에서도 진입 가능: Toolbar의 "이 파이프라인 실행 기록" → `/runs?pipeline_id={현재 id}`.
- 비어 있으면 "아직 실행 이력이 없습니다" 안내.

> MVP는 페이지네이션 없이 전체를 최신순으로 보여준다. 이력이 많아지면 `?limit/offset`(또는 `?pipeline_id` 필터)을 백엔드에 더한다 — 그때까지는 단순 유지.

---

## 11. 검증·가드 (백엔드 `validate_graph`를 프론트 UX로 미러링)

> **백엔드가 진짜 게이트**(원칙 ⑤). 프론트 가드는 422를 만나기 전에 **친절히 안내**할 뿐. 같은 규칙을 양쪽에 두 번 적되, 프론트는 "막기"보다 "알려주기" 위주.

| 백엔드 규칙(graph.py) | 프론트 가드(어디서) |
| --- | --- |
| Input 정확히 1개 | 팔레트에서 2번째 Input 추가 비활성(§7-1) |
| Output 정확히 1개 | 팔레트에서 2번째 Output 추가 비활성 |
| Agent `label` 고유 | AgentPanel에서 **비었거나** 중복인 label이면 빨간 안내 + 실행 버튼 비활성(빈 label은 `None` 키로 충돌·집계 키가 깨짐) |
| Agent `model` 필수 | model 미선택이면 노드에 경고 표시 + 실행 비활성 |
| 입력 타입은 5종만 | InputPanel의 type은 Select라 애초에 5종만 선택 가능 |
| 끊긴 엣지 거부 | React Flow가 노드 삭제 시 연결 엣지를 자동 제거 → 자연 충족 |
| 사이클 금지(DAG) | `isValidConnection`으로 역방향/자기연결 차단(완전한 사이클 검사는 실행 시 백엔드가) |

- **실행 전 점검**: Run 버튼을 누를 때 위 항목을 한 번 점검해 문제 목록을 보여주고, 통과해야 `start` 호출(서버 왕복 전에 거른다).
- **그래도 422가 나면**: 응답 `detail`(한국어)을 토스트로 그대로 표시 — 프론트가 못 잡은 케이스의 안전망.

> **연결 타입 강제는 안 한다**(Architecture: 타입드 와이어링 미채택). `isValidConnection`은 사이클/자기연결 같은 **구조** 가드만. 출력↔입력 스키마 일치는 강제하지 않는다.

---

## 12. 디자인 시스템 적용 (DESIGN.md → 화면별)

| 화면/요소 | DESIGN.md 컴포넌트·토큰 |
| --- | --- |
| 주요 버튼(저장·실행·새로 만들기) | `button-primary` — brand-green pill, 글자 `on-primary`(teal-deep) |
| 보조 버튼(취소·뒤로) | `button-secondary` — 투명 + hairline-strong 보더, pill |
| 카드(목록·노드·결과) | `card-base` — canvas 배경, `rounded.lg`(12px), hairline 보더 |
| 상단 헤더 띠 | `hero-band-dark`/`promo-banner` 톤 — teal-deep 배경, on-dark 글자 |
| 입력칸(폼·이름) | `text-input` — 44px, hairline-strong, 포커스 시 brand-green-dark 보더 |
| 노드 상태 뱃지 | `badge-green`(done) / 주황(running) / 분홍·빨강(error) / 회색(idle) |
| 모델·타입 선택 | shadcn Select(= text-input 톤) |
| Run 서랍 | shadcn Sheet — canvas 배경, 헤더 teal-deep |
| 토스트(저장/오류) | shadcn Sonner |
| 폰트 | Euclid Circular A(없으면 시스템 폰트 폴백) — `@theme`의 `--font-sans` |
| 본문/제목 위계 | body-md(16) 기본, 카드 제목 heading-5(18·600), 화면 제목 heading-2(36) |

> **DESIGN.md 규칙 준수**: 버튼은 **항상 pill**, 카드는 **12px**, brand-green은 **CTA에만**(본문·큰 면에 쓰지 않음), accent 색(보라·주황 등)은 절제. 노드 상태색은 예외적으로 accent를 쓰되 의미(상태)에 한정.

---

## 13. React Flow 함정 체크리스트 (Architecture §8 — 구현 전 필독)

- [ ] `import '@xyflow/react/dist/style.css'` (없으면 노드 안 보임).
- [ ] `nodeTypes`는 **모듈 스코프 상수**(`nodeTypes.ts`). 컴포넌트 안에서 만들면 무한 리렌더.
- [ ] 훅(`useReactFlow`/`updateNodeData`/`screenToFlowPosition`) 쓰는 컴포넌트는 전부 `<ReactFlowProvider>` 안.
- [ ] `node.data` 직접 변경 ❌ → 항상 `updateNodeData(id, partial)`.
- [ ] 드롭 위치는 `screenToFlowPosition(clientX, clientY)`.
- [ ] 노드 안 `<input>/<textarea>`엔 `className="nodrag"`(MVP는 입력칸을 우 패널로 몰아 회피).
- [ ] **노드 타입 narrowing은 `is` 가드로**(5단계 학습): `Node`의 `type`이 선택적(`type?`)이라 `switch(node.type)`·인라인 `n.type==='agent' && n.data...`가 일부 TS(에디터 내장 버전 등)에서 union을 못 좁힌다 → `nodeTypes.ts`의 `isInputNode`/`isAgentNode`/`isOutputNode`(`n is X`) 가드 사용(단언이라 모든 버전·도구에서 동작). 검증 결과 객체도 태그 유니온 대신 평평한 `{value, error}`로 두면 호출부 narrowing이 아예 불필요.
- [x] 폴링 반영은 `onDelta` 콜백이 받은 **변한 노드만** 패치 — 스냅샷 통째 교체 ❌. ✅구현: `updateNodeData`(=`onNodesChange` 호출→dirty 유발) 대신 **함수형 `setNodes`(`applyGlow`)**로 dirty 없이 패치(`run.nodes` 누적은 훅 내부, §9).
- [ ] 저장(`toObject()`) 전에 런타임 필드(`status`/`output`) 제거(§5-2).
- [ ] **데스크톱 전제** — 팔레트 DnD는 HTML Drag&Drop이라 태블릿/터치 미지원.
- [ ] (향후 Router) 한 노드에 source 핸들 여러 개 → 각 핸들 **고유 id** 필수 + 동적이면 `useUpdateNodeInternals`.
- [ ] (향후 Subflow) `parentId`는 시각 그룹일 뿐, 실행 단위가 아님(백엔드 flatten 담당).

---

## 14. 구현 순서 ("한 PR = 한 개념", 입문자 친화)

각 단계가 **눈으로 확인 가능한 결과**를 내도록 쪼갰다.

| 순서 | 내용 | 확인 방법 |
| --- | --- | --- |
| 1 | **셋업** — shadcn init + `@/` 별칭 + 디자인 토큰(`@theme`) + RF CSS import | `bg-brand-green` 버튼이 초록 pill로 보임 |
| 2 | **라우터 + 목록** — `router.tsx` + `PipelinesPage`(loader) | `/`에서 파이프라인 카드 목록이 뜸(빈 상태 포함) |
| 3 | **에디터 셸 + 캔버스** — `EditorPage`(Provider) + `Canvas` + 커스텀 노드 3종(`NodeShell`) | 빈 캔버스에 Input/Output 기본 노드가 보이고 드래그 이동됨 |
| 4 | **팔레트 DnD + 연결** — `Palette` 드래그→드롭, `onConnect`, `isValidConnection` | Agent를 드롭하고 Input→Agent→Output 연결됨 |
| 5 | **속성 패널** — `PropertyPanel` + Input/Agent/Output 폼(`updateNodeData`) | 노드 클릭→우 패널에서 label/model/prompt 편집됨 |
| 6 | **저장/불러오기** — Toolbar 저장(POST/PUT) + 에디터 loader(GET) | 저장 후 새로고침해도 그래프가 복원됨 |
| 7 | **실행 + 폴링** — `Playground` + `useRunPolling` + `RunView` | 입력 넣고 실행→노드가 `running→done`으로 빛나고 final_result 표시 ✅ |
| 8 | **검증 가드 + 토스트** — 실행 전 점검 + 422 메시지 표시 + Sonner | 잘못된 그래프/입력에 친절한 안내가 뜸 |
| 9 | ✅ **백엔드 `GET /api/runs`** — `RunSummary` 스키마 + `list_runs` 핸들러 + 테스트(§5-5) | **완료** — `test_api_runs.py` 3개 통과(전체 54개) |
| 10 | **로그 화면** — `LogsPage`(`/runs`, loader) + `RunDetailPage`(`/runs/:runId`, `RunView` 재사용) | 목록에서 행 클릭→실행 상세가 전체화면으로 보임 |

> 1차 검증 use case(Architecture §1): 6~7단계 후 "얇은 답변 → 재질문 목록 생성"을 end-to-end로 확인하면 핵심 MVP 완료. **9는 이미 끝났다(백엔드 선행 완료)** — 10(로그 화면)은 7번의 `RunView`를 재사용해 붙이기만 하면 된다.

---

## 15. 백엔드 변경 & 향후 자리

**추가 완료한 백엔드(D5):**
- ✅ **`GET /api/runs`**(실행 이력 목록) — §5-5에 계약·구현. 로그 목록 화면(`/runs`)의 데이터원. (테스트 포함 54개 통과)

**아직 안 하는 것(필요해지면):**
- **실행 재생**(`GET /api/runs/{id}/logs`, seq 순 단계별 타임라인) — 상세 페이지는 `GET /api/runs/{id}`의 최종 상태로 충분. "한 단계씩 되감기"가 필요해지면 추가.
- **로그 페이지네이션/필터 확장**(`?limit/offset`) — 이력이 많아지면.

**향후 노드(Architecture 계획 — 지금은 자리만 비워둠):**
- **Router**(Phase 2): 멀티 출력 핸들(각 고유 id) + 조건 분기 UI. 노드 상태에 `skipped` 추가 표시.
- **Subflow**(Phase 3): 저장된 파이프라인을 1개 노드로 끌어다 쓰는 팔레트 항목(`pipelineId` 참조).
- **Loop**(Phase 5): 반복 본문 파이프라인 지정 + `maxIterations` 입력.
- **Tools**(Phase 6): AgentPanel에 도구 체크박스(`data.tools`).

> 이들은 모두 **현재 설계 위에 얹힌다** — 노드 타입 1개 추가 + 패널 1개 추가 수준. 캔버스·폴링·저장 구조는 그대로 재사용한다.

---

## 부록 A. 컴포넌트 ↔ 책임 한 줄 요약

| 파일 | 책임 |
| --- | --- |
| `router.tsx` | 라우트 지도(경로→화면 + 데이터 함수 참조) |
| `lib/routeData.ts` | ✅2단계 — 라우트 loader/action 로직(router가 import) |
| `lib/api.ts` | axios 인스턴스 + 타입된 API 함수(유일한 네트워크 계층) |
| `lib/types.ts` | 백엔드 계약의 TS 미러(§5) |
| `lib/useRunPolling.ts` | 유일한 폴링 `useEffect` |
| `pages/PipelinesPage.tsx` | 파이프라인 목록(카드 그리드) |
| `pages/EditorPage.tsx` | `<ReactFlowProvider>` + 3분할 셸 |
| `pages/LogsPage.tsx` | 실행 이력 테이블(`GET /api/runs`) |
| `pages/RunDetailPage.tsx` | 한 실행 전체화면(`RunView` 재사용) |
| `pages/ErrorPage.tsx` | loader 에러 공용 화면(`errorElement` — §3·§6) |
| `run/RunView.tsx` | 실행 결과 렌더 — Drawer와 상세 페이지가 공유 |
| `editor/Palette.tsx` | 노드 드래그 소스 |
| `editor/Canvas.tsx` | `<ReactFlow>` + 드롭/연결/선택 |
| `editor/nodes/*` | 캔버스에 그려지는 노드(상태 뱃지·핸들) |
| `editor/panels/*` | 우 속성 패널 폼(`updateNodeData`) |
| `editor/Toolbar.tsx` | 이름·저장·실행·뒤로 |
| `editor/Playground.tsx` | 실행 서랍("플레이그라운드"): 입력폼 + 실행/취소 + `<RunView/>` |

## 부록 B. 결정 요약 (모두 ✅확정)

| 결정 | 확정 내용 | 관련 |
| --- | --- | --- |
| D1 화면 구성 | 목록 + 에디터 + 로그(목록·상세), 실행은 Drawer | §3 |
| D2 데이터 로딩 | react-router loader/action (`useEffect` 0개) | §6 |
| D3 저장 | 수동 "저장" 버튼 | §7-5 |
| D4 outputSchema | JSON Textarea + 프리셋(나중에 비주얼 빌더) | §8-2 |
| D5 로그 페이지 | 백엔드 `GET /api/runs` 1개 추가 + LogsPage·RunDetailPage(RunView 공유) | §3·§5-5·§10-2 |
