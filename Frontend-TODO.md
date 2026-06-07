# agent-system 프론트엔드 개발 TODO

> 이 문서는 [Frontend-Design.md](./Frontend-Design.md)(Phase 7 — 노드 에디터) 설계를 **개발 순서대로 펼친 체크리스트**입니다.
> 위에서 아래로 한 단계씩 끝내고 `- [ ]` → `- [x]`로 체크하며 진행하세요.
> 각 단계는 **눈으로 확인 가능한 결과**를 냅니다. **검증을 통과해야 다음 단계**로 넘어갑니다.
> 큰 결정(D1~D5)은 설계서에서 모두 ✅확정됐습니다 — 이 문서는 "무엇을 만들지"가 아니라 **"어떤 순서로 만들지"** 입니다.

| 항목 | 내용 |
| --- | --- |
| 전제 | 백엔드 ✅ 완료 · 디자인 시스템([DESIGN.md](./DESIGN.md)) ✅ 존재 · 프론트는 **빈 Vite 스캐폴드**(`src/App.tsx`만 있음) |
| 핵심 원칙 | **shadcn 최대 · 상태/`useEffect` 최소 · 백엔드 계약을 그대로 따른다** ([Frontend-Design.md §1](./Frontend-Design.md)) |
| 설계 출처 | 단계 번호는 [Frontend-Design.md §14 구현 순서](./Frontend-Design.md)와 1:1로 맞췄습니다 |

---

## 진행 현황 한눈에

| 단계 | 내용 | 확인 방법(검증) | 상태 |
| --- | --- | --- | --- |
| **1** | 셋업 (shadcn + `@/` 별칭 + 디자인 토큰 + RF CSS) | `bg-brand-green` 버튼이 초록 pill로 보임 | ✅ |
| **2** | 기초 계층(lib) + 라우터 + 파이프라인 목록 | `/`에서 파이프라인 카드 목록이 뜸(빈 상태 포함) | ✅ |
| **3** | 에디터 셸 + 캔버스 + 커스텀 노드 3종 | 빈 캔버스에 Input/Output 노드가 보이고 드래그 이동됨 | ✅ |
| **4** | 팔레트 DnD + 연결 | Agent를 드롭하고 Input→Agent→Output 연결됨 | ✅ |
| **5** | 속성 패널 (Input/Agent/Output 폼) | 노드 클릭→우 패널에서 label/model/prompt 편집됨 | ✅ |
| **6** | 저장 / 불러오기 | 저장 후 새로고침해도 그래프가 복원됨 | ✅ |
| **7** | 실행 + 폴링 + RunView | 입력 넣고 실행→노드가 `running→done`으로 빛나고 결과 표시 | ✅ (정적 통과·브라우저 E2E 사용자 확인 권장) |
| **8** | 검증 가드 + 토스트 | 잘못된 그래프/입력에 친절한 안내가 뜸 | ✅ (정적 통과·브라우저 E2E 사용자 확인 권장) |
| **9** | (백엔드) `GET /api/runs` | `test_api_runs.py` 3개 통과 | ✅ **완료** |
| **10** | 로그 화면 (목록 + 상세) | 목록에서 행 클릭→실행 상세가 전체화면으로 보임 | ✅ (정적 통과·브라우저 E2E 사용자 확인 권장) |

> **핵심 MVP 지점**: 1차 검증 use case는 **6~7단계** 후 "얇은 답변 → 재질문 목록 생성"을 end-to-end로 확인하는 것입니다([Frontend-Design.md §14](./Frontend-Design.md)). 거기까지가 진짜 MVP, 8·10은 다듬기·이력 화면입니다.

---

## 시작 전 — 대원칙 (5줄만 기억)

1. **공식문서 확인 후 개발.** 기억·추측 금지. React Flow v12·react-router v7·shadcn(Tailwind v4)은 버전마다 API가 다릅니다 → [CLAUDE.md References](./CLAUDE.md)의 공식 링크로 시그니처를 확인하고 작성.
2. **shadcn 최대.** 직접 만드는 컴포넌트는 "노드 본체"·"패널 레이아웃"뿐. 버튼·입력·선택·스위치·서랍·뱃지·토스트는 전부 shadcn ([Frontend-Design.md §1](./Frontend-Design.md)).
3. **상태는 3덩어리만.** ① `nodes`/`edges`(React Flow 훅) ② `selectedNodeId` ③ 실행 폴링. 서버 데이터는 router **loader**가 들고, 파생값은 **계산**(state ❌).
4. **`useEffect`는 단 한 곳** — `lib/useRunPolling.ts`(실행 폴링)뿐. 데이터 로딩·저장은 loader/action으로.
5. **백엔드가 진짜 게이트.** 프론트 검증은 "친절한 안내"일 뿐. 최종 거부는 백엔드 **422**가 하고, 프론트는 그 메시지를 그대로 보여준다 ([Frontend-Design.md §11](./Frontend-Design.md)).

---

## 0. React Flow 함정 체크리스트 (구현 내내 곁에 둔다)

> [Frontend-Design.md §13](./Frontend-Design.md) — 한 줄이라도 어기면 "노드가 안 보임 / 무한 리렌더 / 입력 중 노드가 끌려감" 같은 입문자 킬러 버그가 납니다. 해당 단계에서 다시 확인하세요.

- [x] `import '@xyflow/react/dist/style.css'` (없으면 노드 안 보임) — 1단계
- [x] `nodeTypes`는 **모듈 스코프 상수**(`nodeTypes.ts`). 컴포넌트 안에서 만들면 무한 리렌더 — 3단계
- [x] 훅(`useReactFlow`/`updateNodeData`/`screenToFlowPosition`)은 전부 `<ReactFlowProvider>` 안에서 — 3단계
- [x] `node.data` 직접 변경 ❌ → 항상 `updateNodeData(id, partial)` — 5단계
- [x] 드롭 위치는 `screenToFlowPosition(clientX, clientY)` — 4단계
- [x] 노드 안 `<input>/<textarea>`엔 `className="nodrag"` (MVP는 입력칸을 우 패널로 몰아 회피 — 노드 본체엔 입력칸 0개) — 3·5단계
- [x] 폴링 반영은 `onDelta`가 받은 **변한 노드만** 패치(`applyGlow`) — 함수형 `setNodes`로(스냅샷 통째 교체 ❌·`onNodesChange` 안 거쳐 dirty 없음) — 7단계
- [x] 저장(`toObject()`) 전에 런타임 필드(`status`/`output` + 노드 레벨 `selected`/`dragging`) 제거 — 6단계 (`stripRuntimeFields`)
- [ ] **데스크톱 전제** — 팔레트 DnD는 HTML Drag&Drop이라 태블릿/터치 미지원

---

## 1. 셋업 — shadcn + `@/` 별칭 + 디자인 토큰 + RF CSS

*[Frontend-Design.md §2](./Frontend-Design.md)*

- **할 일**: 빈 스캐폴드에 shadcn/ui를 깔고, `@/` 경로 별칭을 연결하고, DESIGN.md 색을 Tailwind v4 `@theme`에 심고, React Flow CSS를 import한다.
- **방법**:
  - [x] **shadcn init** — `pnpm dlx shadcn@latest init` (Tailwind v4 + React 19 조합이라 **최신 CLI** 필요). ⚠ 실제 latest=4.10(프리셋 방식)이라 `--base radix --preset nova`로 진행.
  - [x] **`@/` 별칭 3곳** — (ⓐ) `tsconfig.json`·`tsconfig.app.json`에 `"paths": { "@/*": ["./src/*"] }` (ⓑ) `vite.config.ts`에 `resolve.alias` 추가 (ⓒ) `@types/node`는 이미 있으니 `path` 사용 가능. ⚠ TS6는 `baseUrl` deprecated → `paths`만 사용.
  - [x] **컴포넌트 추가** — `button card input textarea select switch label sheet badge sonner dialog dropdown-menu tabs`.
  - [x] **RF CSS** — `main.tsx`에 `import '@xyflow/react/dist/style.css'` (⚠ 없으면 노드가 안 보임 — §0).
  - [x] **디자인 토큰** — `index.css`의 `@theme`에 DESIGN.md 색/모서리 심기([Frontend-Design.md §2-3](./Frontend-Design.md) 코드 그대로: brand-green·teal-deep·status색·`--radius-card`).
  - [x] **shadcn 변수 덮어쓰기** — `:root`에서 `--primary: var(--color-brand-green)`, `--primary-foreground: #001e2b`, `--background: #ffffff` + Button 기본 클래스에 `rounded-full`(DESIGN.md "버튼은 항상 pill").
- **검증**: 아무 화면에나 `<Button className="bg-brand-green">`을 띄웠을 때 **초록 pill 버튼**으로 보이면 토큰·shadcn·별칭이 모두 연결된 것.

---

## 2. 기초 계층(lib) + 라우터 + 파이프라인 목록

*[Frontend-Design.md §4·§5·§6·§10-1](./Frontend-Design.md)*

- **할 일**: 모든 화면이 의존하는 **기초 4파일**(types·api·constants·utils)을 먼저 깔고, 라우터를 연결하고, 첫 화면(파이프라인 목록)을 loader로 띄운다.
- **방법 — 기초 계층(`lib/`, 목록보다 먼저)**:
  - [x] **`lib/types.ts`** — 백엔드 계약 TS 미러([Frontend-Design.md §5-2](./Frontend-Design.md) 그대로): `NodeType`/`InputField`/`*NodeData`/`PipelineSummary`/`PipelineResponse`/`RunStatus`/`NodeState`/`RunStatusResponse`/`RunSummary`. **이름을 바꾸지 않는다**(원칙 ④). + 미정의였던 `ReactFlowGraph`(@xyflow 타입) 정의.
  - [x] **`lib/api.ts`** — axios 인스턴스 + 타입된 함수: `listPipelines`/`getPipeline`/`createPipeline`/`updatePipeline`/`deletePipeline`/`startRun`/`getRun(id, since)`/`cancelRun`/`listRuns`. baseURL=`VITE_API_BASE_URL || http://localhost:8000`, 인터셉터로 `.data` 언래핑. (유일한 네트워크 계층 — [Frontend-Design.md §5-1](./Frontend-Design.md) API 표.)
  - [x] **`lib/constants.ts`** — `MODEL_OPTIONS`·`INPUT_TYPES`·`NODE_DEFAULTS` ([Frontend-Design.md §5-4](./Frontend-Design.md)).
  - [x] **`lib/utils.ts`** — `cn()`(shadcn 기본) + `formatUtc(s)`(⚠ 시각은 naive UTC라 `new Date(s + "Z")` — [§5-1](./Frontend-Design.md)) + 토스트 detail 헬퍼(`toMessage`, 문자열/배열 2형태 — [§5-1](./Frontend-Design.md)). ⚠ `coerceInputs()`는 7단계에서 추가(이번엔 미작성).
- **방법 — 라우터·목록**:
  - [x] **`router.tsx`** — `createBrowserRouter`로 5개 라우트 + 루트 `errorElement` ([Frontend-Design.md §6](./Frontend-Design.md) 코드 그대로). 4개 화면 모두 **loader**로 선행 로딩(`useEffect` 0). loader/action은 **`lib/routeData.ts`**로 분리해 import.
  - [x] **`pages/ErrorPage.tsx`** — `useRouteError()`로 받아 **404**("찾을 수 없습니다" + 목록 링크) / 그 외("잠시 후 다시 시도") 분기 ([§3](./Frontend-Design.md)). axios 404 + `isRouteErrorResponse` 404 모두 처리.
  - [x] **`pages/PipelinesPage.tsx`** — loader=`listPipelines`, **카드 그리드(3-up)**(이름·설명·수정일), 클릭→`/editor/{id}`, 카드 메뉴(삭제 확인 **AlertDialog** → action+fetcher로 자동 재검증), 우상단 **"+ 새 파이프라인"**(brand-green pill)+**"로그"** 링크, **빈 상태** CTA ([§10-1](./Frontend-Design.md)). 복제는 백엔드 미지원으로 보류.
  - [x] **`main.tsx`** — `RouterProvider`로 교체 + 전역 `<Toaster>`.
- **검증**: `/`에서 파이프라인 카드 목록이 뜬다(데이터 0건이면 빈 상태 안내). "+ 새 파이프라인" 클릭 시 `/editor/new`로 이동. ✅ `tsc -b`+`vite build`+`eslint` 통과.

> ✅ **구현 메모(2단계 — 설계와 달라진 점)**: ⓐ loader/action을 **`lib/routeData.ts`**로 분리(router.tsx는 순수 라우트 지도 — react-refresh 규칙 + 배선/로직 분리). ⓑ 파괴적 삭제 확인에 shadcn **`alert-dialog`** 추가. ⓒ axios baseURL=`VITE_API_BASE_URL || http://localhost:8000`. ⓓ 미빌드 라우트(에디터/로그/상세)는 **`components/Placeholder.tsx`**로 임시 연결(3·10단계에 교체). ⓔ `coerceInputs`는 7단계로 미룸.

---

## 3. 에디터 셸 + 캔버스 + 커스텀 노드 3종

*[Frontend-Design.md §7-2·§7-3·§13](./Frontend-Design.md)*

- **할 일**: 에디터 페이지 골격(`<ReactFlowProvider>` + 3분할)을 세우고, 캔버스와 커스텀 노드 3종(`NodeShell` 재사용)을 그린다.
- **방법**:
  - [x] **`editor/nodeTypes.ts`** — ⚠ **모듈 스코프 상수** `{ input, agent, output }` (컴포넌트 안에서 만들면 무한 리렌더 — §0).
  - [x] **`editor/nodes/NodeShell.tsx`** — 공통 껍데기(아이콘 + 제목 + **상태 뱃지** + `<Handle>`), shadcn Card 기반. 3노드가 재사용(원칙 ①).
  - [x] **`InputNode`/`AgentNode`/`OutputNode`** — 핸들 방향만 다르게: Input=출력만(`source`) / Agent=입력1(`target`)+출력1(`source`) / Output=입력만(`target`). 본체는 **요약만**(모델명 등), 편집은 우 패널 ([§7-3](./Frontend-Design.md)).
  - [x] **상태 뱃지 색** — `idle`(회색)/`running`(주황·점멸)/`done`(초록)/`error`(분홍·빨강) — `@theme`의 status 토큰 사용.
  - [x] **`editor/Canvas.tsx`** — `<ReactFlow>` + `useNodesState`/`useEdgesState` + `onNodesChange`/`onEdgesChange` + `<Background/>`·`<Controls/>`·`<MiniMap/>`(선택), 배경 `--color-surface`.
  - [x] **`pages/EditorPage.tsx`** — `<ReactFlowProvider>`로 전체를 감싸고(§0), 3분할 레이아웃 자리 잡기(Toolbar 상단 / Palette 좌 / Canvas 중 / PropertyPanel 우 — 뒤 단계에서 채움).
  - [x] **`/editor/new`** — 빈 캔버스에 Input·Output을 **1개씩 미리 배치**.
- **검증**: `/editor/new`에서 빈 캔버스에 Input/Output 기본 노드가 보이고, 마우스로 **드래그 이동**이 된다. ✅ `tsc -b`+`vite build`+`eslint` 통과.

> ✅ **구현 메모(3단계 — 설계와 달라진 점)**: ⓐ `lib/types.ts`의 `*NodeData` 3종을 **`interface`→`type`** 변환 — RF v12 `Node<Data,_>`가 data에 `Record<string,unknown>`을 요구하는데 interface는 이를 자동 만족 못 함(공식 TS 가이드 권장). ⓑ ⚠ 노드 타입명 `input`/`output`이 **RF 내장 노드 타입과 이름 충돌** → 기본 노드 박스(검은 테두리·150px·가운데정렬·선택 그림자)가 우리 Card 뒤에 같이 그려지는 **이중 박스** 발생. `index.css`에서 `.react-flow__node-input/output`를 `!important`로 무력화(style.css가 늦게 import돼 우선순위가 높음) → **Card가 곧 노드**, 핸들이 카드 가장자리에 정렬. ⓒ `NODE_DEFAULTS`를 고정 객체 → **팩토리 함수**(`NODE_DEFAULTS.input()`)로 — 펼쳐 써도 중첩 배열/객체가 공유되지 않게(오염 방지). ⓓ 핸들은 inline style로 크게+연한 초록 점(기본 회색 점이 작아 안 보임). ⓔ 핸들 방향=안쪽 향함(Input source=오른쪽 / Output target=왼쪽) — 연결선이 왼→오로 흐르게. ⓕ `idle`은 `NodeStatus`(계약)에 없어 `status===undefined`를 idle로 폴백(계약 타입 불변). ⓖ `/editor/:pipelineId`는 아직 **Placeholder**(그래프 복원은 6단계) — EditorPage는 `/editor/new`만 연결. ⓗ Canvas가 `nodes`/`edges` 상태를 내부 보유(5·6단계에서 EditorPage로 끌어올림 예정).

---

## 4. 팔레트 DnD + 연결

*[Frontend-Design.md §7-1·§7-2·§11](./Frontend-Design.md)*

- **할 일**: 좌측 팔레트에서 노드를 끌어다 캔버스에 떨구고(drop), 노드끼리 연결(edge)한다.
- **방법**:
  - [x] **`editor/Palette.tsx`** — Input/Agent/Output 3종을 **드래그 카드**(shadcn Card)로. `onDragStart`에서 `event.dataTransfer.setData("application/reactflow", nodeType)`.
  - [x] **Input/Output 1개 제한** — 캔버스에 이미 있으면 해당 팔레트 항목을 **disabled** 처리(2개 만드는 실수 사전 차단 — [§7-1](./Frontend-Design.md)·[§11](./Frontend-Design.md)).
  - [x] **Canvas `onDrop`** — ⚠ `screenToFlowPosition(clientX, clientY)`로 좌표 변환(§0) → 그 타입의 새 노드를 기본 data와 함께 추가.
  - [x] **Canvas `onConnect`** — 엣지 추가.
  - [x] **Canvas `isValidConnection`** — 자기 자신/역방향(사이클) 연결 차단(구조 가드만, 스키마 일치 강제 ❌ — [§11](./Frontend-Design.md)).
  - [x] **Canvas `onNodeClick`** — `setSelectedNodeId(node.id)`(우 패널용 상태, 5단계에서 사용).
- **검증**: 팔레트에서 Agent를 드롭하고 **Input→Agent→Output**으로 연결된다. Input/Output을 2개째 만들려 하면 팔레트가 비활성이다. ✅ `tsc -b`+`vite build`+`eslint` 통과.

> ✅ **구현 메모(4단계 — 설계와 달라진 점 / 리뷰·`/simplify` 반영 후 최종)**: ⓐ **상태 소유 = `EditorPage`**, `Canvas`는 props만 받는 **컨트롤드 표면**(내부 `useNodesState`/`useEdgesState` 제거). 상태 끌어올림을 **4단계로 앞당김**(팔레트가 노드 개수를·우 패널이 `selectedNodeId`를 알아야 해서). 한때 `EditorShell`로 한 겹 더 나눴으나 그 훅들은 `<ReactFlowProvider>`가 불필요(`useReactFlow`는 Canvas에만) → `/simplify`에서 **EditorPage로 합침**(Provider는 Canvas를 감싸는 JSX만). ⓑ **`NODE_META`**(`lib/constants.ts`)에 노드별 `{label, icon, single}`을 모아 **팔레트·커스텀 노드 3종·기본 data가 공유**(라벨/아이콘/단일제한 1곳) + DnD MIME 공유 상수 **`RF_DRAG_MIME`**. ⓒ **`createNode(type, position)`** 팩토리(seed·드롭 공유) — id=`crypto.randomUUID?.() ?? 시각+난수`(보안 컨텍스트 밖 폴백), switch `default: throw`로 미지원 타입 방어. seed는 **`useState` 게으른 초기화**(모듈 상수 고정 회피 → 마운트마다 새 id). ⓓ `isValidConnection`=RF 공식 **prevent-cycles**(`getOutgoers` DFS)+`getNodes()`/`getEdges()`로 **최신 그래프** 읽어 stale closure 회피. ⓔ **선택 해제**: `onPaneClick`(빈 곳 클릭)·`onNodesDelete`(노드 삭제 시 죽은 `selectedNodeId` 정리 → 5단계 패널이 유령 노드 안 읽음). ⓕ `onDragOver` `preventDefault()` 필수(없으면 `onDrop` 안 뜸) + `onDrop`에 Input/Output **2차 방어** 가드. ⓖ DnD는 `dataTransfer.setData`(공식 최신 예제의 DnD context 대신 — **데스크톱 전제** §13). ⓗ 우 패널은 5단계까지 placeholder(선택 노드 id 일부 표시로 `onNodeClick` 배선 확인).

---

## 5. 속성 패널 — Input / Agent / Output 폼

*[Frontend-Design.md §8](./Frontend-Design.md)*

- **할 일**: 선택된 노드를 우측 패널에서 편집한다. 편집은 **`updateNodeData(id, partial)`로만**(§0).
- **방법**:
  - [x] **`editor/panels/PropertyPanel.tsx`** — 선택 노드의 `type`에 따라 아래 셋 중 하나를 렌더. 선택 노드 없으면 안내 문구. ⚠ "선택된 노드 객체"는 `nodes.find(n => n.id === selectedNodeId)`로 **계산**(별도 state ❌ — 원칙 ②).
  - [x] **`InputPanel.tsx`** — `inputSchema` 빌더(행마다 label·type Select·required Switch·삭제 + "+ 칸 추가"). `id`는 자동 생성하고 **한 번 만들면 유지**(label만 바꿔도 id 불변 — 백엔드가 id를 키로 씀). ⚠ `sampleInputs`는 **7단계로 미룸**(실행 폼과 함께 — 사용자 확정).
  - [x] **`AgentPanel.tsx`** — `label`(Input·고유)·`model`(Select=MODEL_OPTIONS·필수)·`systemPrompt`(Textarea)·`userPrompt`(Textarea)·`outputSchema`(**JSON Textarea + 실시간 검증 + 프리셋 버튼**, D4)·`retries`(number)·`fieldId`(Select=Input 필드+"전체"). label 중복/빈값·model 미선택이면 **빨간 안내**([§8-2](./Frontend-Design.md)·[§11](./Frontend-Design.md)).
  - [x] **`OutputPanel.tsx`** — 설정 거의 없음. **설명만**("직접 연결된 Agent 결과를 모읍니다") ([§8-3](./Frontend-Design.md)).
- **검증**: 노드를 클릭하면 우 패널이 열리고, label/model/prompt를 바꾸면 캔버스 노드 요약에 반영된다(`updateNodeData` 경로 확인). ✅ `tsc -b`+`vite build`+`eslint` 통과 + 헤드리스 렌더 확인(패널 마운트·노드 표시, 에러 오버레이 없음).

> ✅ **구현 메모(5단계 — 설계와 달라진 점 / 리뷰·`/simplify` 반영 후 최종)**: ⓐ **`sampleInputs` 편집은 7단계로 미룸**(사용자 확정) — 샘플값은 7단계 실행 입력 폼에서만 실제로 쓰이고 5단계 검증에도 없어, 타입별 컨트롤을 7단계에서 실행 폼과 함께 1번만 만들기로(중복 제거). ⓑ ⚠ **패널은 `useReactFlow().updateNodeData`를 직접 호출**한다 — 우 `<aside>`가 `<ReactFlowProvider>` **안**(EditorPage)이라 가능. @xyflow/react **v12.11** 소스로 확인: controlled 모드(`useNodesState`)에서도 `updateNodeData → setNodes → 배치`가 **`onNodesChange`를 호출**해 EditorPage 상태로 전파되고, 배치는 **layout effect**(페인트 전 동기)로 flush돼 controlled 입력칸 커서 튐 없음. → `setNodes` prop을 패널까지 내릴 필요 없음. ⓒ **`PropertyPanel`의 `key={node.id}`** 로 노드 전환 시 패널 remount → AgentPanel의 로컬 `outputSchema 원문` state가 새 노드로 리셋(`useEffect` 0 유지 — 원칙 ③). 로컬 state는 이 원문 1개뿐(파싱된 객체는 `data`에 저장하므로 "입력 중 원문"을 들 곳이 따로 필요). ⓓ **`outputSchema` 검증**: 빈칸→`null`(순수 텍스트), 유효 객체+최상위 `type:"object"`(백엔드 규칙)일 때만 `data` 갱신, 깨진 JSON은 마지막 정상값 유지 + 빨간 사유. 프리셋 3종은 `constants.ts`의 **`OUTPUT_SCHEMA_PRESETS`**. ⓔ 3패널 공유 레이아웃 조각 **`panels/parts.tsx`**(`PanelBody`·`Field`) 추가(직접 만드는 건 패널 레이아웃뿐 — 원칙 ①). ⓕ `InputField` 고유 id 생성기 **`newId()`**를 `lib/utils.ts`에 추가 — `createNode`도 같은 헬퍼를 쓰도록 통일(중복 제거, 리뷰 반영). ⓖ `fieldId` "전체"는 sentinel `__all__`(Select는 빈 문자열 value 불가) → 저장은 `undefined`. ⓗ **타입 narrowing은 버전 안전하게**: React Flow의 `type`이 선택적(`type?`)이라 `switch(node.type)`·인라인 `n.type==='agent' && n.data...` narrowing이 일부 TS(에디터 내장 버전 등)에서 union을 못 좁힌다 → `nodeTypes.ts`에 `is` 가드(`isInputNode`/`isAgentNode`)를 두고 PropertyPanel·AgentPanel이 사용(`is`는 추론이 아니라 단언이라 모든 버전에서 동작). `outputSchema` 검증 결과도 태그 유니온 대신 **평평한 `{ value, error }`** 로 둬 호출부 narrowing을 아예 없앴다. (프로젝트 `tsc -b`는 처음부터 통과 — 이건 에디터 빨간줄까지 없애는 호환성 보강.)
>
> ✅ **리뷰·`/simplify` 반영(코드리뷰 8건 + 정리)**: ⑴ **`fieldId` 고아 정리** — 입력 칸 삭제(`InputPanel.removeField`)나 Input 노드 삭제(`EditorPage.onNodesDelete`) 시 그 칸을 가리키던 에이전트 `fieldId`를 `undefined`(전체)로 되돌린다(안 하면 백엔드가 빈 입력으로 실행 — `agent_factory` 매칭 0개 필터, graph.py는 `fieldId` 검증 안 함). ⑵ 프리셋은 `commitSchema`가 `stringify→parse`로 **새 객체**를 저장 → 모듈 상수(`OUTPUT_SCHEMA_PRESETS`)를 여러 노드가 같은 참조로 공유하던 오염 방지 + `onChange`·프리셋 쓰기 경로 단일화. ⑶ `retries`는 로컬 원문 state로 '잠시 비움' 허용(0으로 안 튐) + 정수만 저장(`Math.trunc`). ⑷ `label` 중복검사는 백엔드처럼 **raw 비교** + 입력칸 `onBlur`에서 trim(저장 키에 공백 방지). ⑸ `PropertyPanel`에 `isOutputNode` 가드 + 미지정 타입은 "알 수 없는 노드" 안내(향후 노드 타입 대비 — §15). ⑹ 무효 표시를 `aria-invalid`로 연결해 빨간 **테두리**까지(label/model/스키마), 같은 판정은 파생 불리언(`labelError`/`modelMissing`/`schemaInvalid`)으로 1회 계산해 글자·테두리가 어긋나지 않게. ⓘ Reuse·Efficiency·Altitude 각도는 "이미 적정"으로 변경 없음(고아 정리 2곳 분리·`is` 가드·`parts.tsx`·프리셋 위치 모두 올바른 깊이로 확인).

---

## 6. 저장 / 불러오기

*[Frontend-Design.md §7-5·§5-2](./Frontend-Design.md) · 결정 D3(수동 저장 버튼)*

- **할 일**: 상단 Toolbar로 그래프를 저장(POST/PUT)하고, 에디터 진입 시 loader로 복원한다.
- **방법**:
  - [x] **`editor/Toolbar.tsx`** — 이름(shadcn Input, inline 편집) + 설명(선택) + **저장**/**실행**/**뒤로** 버튼.
  - [x] **저장 헬퍼** — `toObject()`로 그래프 추출 → ⚠ **런타임 필드(`status`/`output`) 제거**(§0·[§5-2](./Frontend-Design.md)) → `/editor/new`면 **POST**(생성 후 `/editor/{새 id}` 이동), 기존이면 **PUT**. 성공/실패는 **Sonner 토스트**.
  - [x] **에디터 loader 연결** — `/editor/:pipelineId` loader=`getPipeline` → `graph`(nodes/edges/viewport) 복원.
- **검증**: ✅ `tsc -b`+`vite build`+`eslint` 통과. ⚠ **브라우저 E2E(저장→새로고침→복원·이탈 경고)는 사용자 확인 권장**(헤드리스로는 RF 캔버스 복원을 끝까지 못 봄).

> ✅ **구현 메모(6단계 — 설계와 달라진 점 / 코드리뷰·`/simplify` 반영 후 최종)**: ⓐ **저장 위치 = `Toolbar`**(Provider 안) — 저장은 `useReactFlow().toObject()`가 필요한데 `EditorPage` 본체는 Provider **밖**이라 못 부른다 → 헤더 자리에 `Toolbar`를 둬 충족. 이름/설명은 Toolbar 로컬 state(props로 seed), 저장은 POST/PUT 분기 + 빈 이름 폴백 `"제목 없는 파이프라인"`·빈 설명 `null`. ⓑ **`stripRuntimeFields`(`lib/utils.ts`)** — `data.status`/`output`에 더해 **노드 레벨 `selected`/`dragging`도 제거**(코드리뷰 반영: 선택한 채 저장 시 다시 열면 '유령 선택' 방지). 순수 함수(복사 후 delete). ⓒ **복원 = `EditorPage` 얇은 래퍼 + 내부 `Editor`(한 파일)** — 래퍼가 `useLoaderData()`/`useParams()`를 읽고 **`key={pipelineId ?? "new"}`로 리마운트 경계**를 만든다. ⚠ **공식문서 확인**: RR v7은 같은 라우트에서 `:pipelineId`만 바뀌면 **컴포넌트를 리마운트하지 않고 loader만 재실행** → key가 없으면 seed가 옛 그래프로 남는다(그래서 key 필수). loader 그래프로 `nodes`/`edges`를 seed하고 **viewport는 `defaultViewport`로 복원**(복원 시 `fitView={false}`, 새 파이프라인만 `fitView`). ⓓ **부분 그래프 방어**(코드리뷰 반영) — `restored?.nodes ? ... : createSeedNodes()`(백엔드는 저장 검증을 안 해 `graph`가 `{}`로 올 수 있음 → 크래시 대신 기본 seed). ⓔ **이탈 경고(결정 D3 보완) = `dirty`(useRef) + `useBlocker` + shadcn `AlertDialog`** — 변경 후 **앱 내 이동** 시 확인창. ⚠ **공식문서 확인**: `useBlocker`는 **새로고침/탭 닫기는 못 막는다**(클라이언트 이동만) → 막으려면 `beforeunload`=두 번째 `useEffect`라 **원칙 ③ 지키려 제외**. `dirty`는 state가 아닌 **ref**(저장 후 `clearDirty`를 동기 호출해 우리 리다이렉트가 스스로 안 막히게). 변경 감지는 `onNodesChange`/`onEdgesChange`에서 `select`·`dimensions`를 제외(로드 시 측정 변화로 false-dirty 안 나게 — RF v12.11 확인), `onConnect`/`onDrop`은 직접 `set`이라 변경 이벤트를 안 거쳐 **Canvas에서 `markDirty` 직접 호출**. ⓕ **`/simplify` 반영**: 변경 핸들러 2종을 `useCallback`으로 메모(매 렌더 새 함수가 `<ReactFlow>`에 안 내려가게), 저장 핸들러의 `clearDirty()`+토스트 중복 1회로 합침. ⓖ `router.tsx`의 `/editor/:pipelineId`를 `Placeholder`→`EditorPage`로 교체(loader 유지).

---

## 7. 실행(Run) + 폴링 + RunView  ← 핵심 MVP

*[Frontend-Design.md §9](./Frontend-Design.md)*

- **할 일**: **플레이그라운드**(Run 서랍)에서 입력을 넣고 실행하면, 노드가 실시간으로 빛나고(폴링) 결과가 표시된다. **결과 렌더는 `RunView` 한 컴포넌트로**(Drawer·상세 페이지 공유).
- **방법**:
  - [x] **`lib/useRunPolling.ts`** — ⚠ **프로젝트의 유일한** `useEffect`/`setInterval`([§9 코드](./Frontend-Design.md)). `?since=cursor` 증분 폴링, 받은 cursor를 다음 since로, 델타를 내부에서 **누적**해 `run.nodes`를 항상 전체로 유지, `status`가 `done`/`error`면 정지.
  - [x] **`run/RunView.tsx`** — 상태·`total_tokens`·`total_cost`·노드별 결과·`final_result`. ⚠ `final_result`는 **status로 분기**해 읽는다([§5-2](./Frontend-Design.md)): `done`→`{라벨:결과}`(Output 직속 상류 Agent만, 값은 dict 또는 문자열) / `error`→`{partial, failed_node}`.
  - [x] **`editor/Playground.tsx`** — shadcn **Sheet**(**비모달** — 캔버스가 흐려지지 않고 그대로 보임). ① **입력 폼**(Input 노드 `inputSchema`로 자동 생성, 샘플값 미리 채움) ② **실행/취소 버튼** ③ `<RunView/>`. (버튼·제목은 "플레이그라운드".)
  - [x] **`coerceInputs(schema, raw)`**(`lib/utils.ts`) — ⚠ HTML 입력은 전부 문자열 → `start` 직전 타입 변환(`number`→`Number()`, `boolean`→그대로, `json`→`JSON.parse()`(실패 시 안내 후 전송 막기), `text`/`paragraph`→그대로). 안 하면 백엔드 422([§9-①](./Frontend-Design.md)).
  - [x] **실행** — `POST /api/runs/start { pipeline_id, inputs }`. 저장 안 된 새 파이프라인이면 "먼저 저장하세요" 안내. **캔버스 glow**: `onDelta`가 받은 **변한 노드만** 함수형 `setNodes`(`applyGlow`)로 반영(`updateNodeData`는 dirty를 유발해 안 씀 — §0).
  - [x] **취소** — `POST /api/runs/{id}/cancel`. ⚠ 즉시 안 바뀜 → 폴링으로 `status==="error"`(사유 "실행이 취소되었습니다.") 마감을 확인([§9-5](./Frontend-Design.md)).
- **검증**: 입력을 넣고 실행하면 노드가 `running→done`(또는 `error`)으로 **빛나고**, 완료 시 `final_result`가 표시된다. → **1차 use case "얇은 답변 → 재질문 목록 생성"이 end-to-end로 돌면 핵심 MVP 완료.** ✅ `tsc -b`+`vite build`+`eslint` 통과. ⚠ **브라우저 E2E(실제 실행→glow→결과)는 백엔드 기동 후 사용자 확인 권장**(헤드리스로는 폴링·glow 흐름을 끝까지 못 봄).

> ✅ **구현 메모(7단계 — 설계와 달라진 점)**: ⓐ **샘플값 편집 UI 보류**(사용자 확정) — 실행 폼은 `inputSchema`로만 자동 생성하고 `sampleInputs`가 있으면 prefill만. ⓑ **미저장 시 실행 차단**(사용자 확정) — 백엔드는 `pipeline_id`로 *저장된* 그래프를 실행하므로, `pipelineId===null`이거나 `isDirty()`면 "먼저 저장하세요" 토스트 후 실행을 막는다. ⓒ ⚠ **Playground는 `Toolbar` 안**(Provider 안)에 두고, **`runId`+`useRunPolling`은 Sheet *바깥*(컴포넌트 최상위)**에 둔다 — shadcn Sheet(radix Dialog)는 닫히면 내용이 unmount돼 폴링이 끊기기 때문. 서랍 열림과 무관히 Toolbar는 마운트 유지. ⓔ **`RunView({ run, nodeLabels? })`** — 노드별 결과를 `node_id`(UUID) 대신 라벨로 보여주려 선택적 `nodeLabels` 추가(에디터는 `getNodes()`로 매핑 전달, 10단계 상세 페이지는 라벨 없으면 id 폴백). 최종 결과(done)는 백엔드가 이미 라벨 키로 집계. ⓕ `coerceInputs`는 평평한 `{values, errors}`(§13 태그 유니온 회피) — number/json 파싱 오류만 잡고 required는 8단계+백엔드 422가 맡는다.
>
> ✅ **피드백 반영(사용자 5건)**: ⑴ **실행 중 서랍 닫기 차단** — `handleOpenChange`가 `running`이면 닫기를 무시(취소하거나 끝나야 닫힘). X 버튼도 실행 중엔 숨김(`showCloseButton={!running}`). ⑵ **캔버스가 흐려지던 문제** — Sheet를 **`modal={false}` + `showOverlay={false}`**(sheet.tsx에 prop 추가)로 바꿔 캔버스가 그대로 밝게 보이고, `onInteractOutside` preventDefault로 캔버스를 클릭해도 안 닫힌다. ⑶·⑷ **뱃지는 실행 중에만** — `NodeShell`은 `status`가 있을 때만 뱃지 렌더(상시 "대기" 뱃지 제거), 서랍을 닫으면 `clearGlow()`로 status/output을 비워 편집 모드에선 뱃지가 사라진다. ⑸ **실행 중 연결선 데이터 흐름 애니메이션** — `EditorPage`가 노드 status에서 파생한 `displayEdges`로, 실행 중이면(노드 하나라도 `running`) **모든 엣지**에 `animated`(별도 state 없음·끝나면 자동 정지). ⓖ ⚠ **글로우를 `updateNodeData`→`함수형 setNodes`로 변경** — 함수형 set은 `onNodesChange`를 거치지 않아 글로우가 그래프를 dirty로 만들지 않는다(이전 `runActive` ref 트릭 불필요·제거, dirty 오탐 근본 해결). 저장 시 엣지 `animated`도 `stripRuntimeFields`가 제거.
>
> ✅ **이름 변경**: `RunDrawer` → **`Playground`**(파일·컴포넌트·버튼/제목). 실행 로직 이름(`run`/`runId`/`useRunPolling`/`RunView`/`api.startRun`)은 백엔드 "run" 개념과 1:1이라 유지 — 플레이그라운드는 그 실행을 시작·관찰하는 **UI 표면**.
>
> ✅ **코드리뷰 반영(`/code-review`)**: ⚠ **폴링 에러 처리** — `useRunPolling`의 `tick`을 `try/catch/finally`로 감싸 ① 실패 시 `clearInterval`로 **무한 재시도를 멈추고** `run`을 `status:"error"`(사유 포함)로 마감(첫 틱 실패로 `run`이 null이어도 `run_id`를 채워 `running`이 풀려 **서랍이 닫힌다**) ② `inflight` 플래그로 응답이 1초보다 느릴 때 **중복 요청 방지** ③ `prev.run_id === data.run_id`(같은 run)일 때만 이전 nodes 병합(재실행 시 옛 실행의 유령 노드 방지).
>
> ✅ **정리 반영(`/simplify`)**: ⓗ 상태 뱃지 라벨·색 `STATUS_META`를 **`lib/constants.ts`의 `RUN_STATUS_META`로 추출** → `NodeShell`·`RunView`가 공유(중복 제거). ⓘ 입력 칸 타입별 컨트롤을 **모듈 스코프 `FieldControl` 컴포넌트**로(삼항 체인 제거 + Playground 안에서 정의 시 remount→포커스 튐 함정 회피, props로 `value`/`onChange`). ⓙ `RunView`의 토큰·소요시간을 `[...].filter(Boolean).join(" · ")`로 단순화. ⓚ `Playground`의 `schema`·`nodeLabels`는 서랍이 `open`일 때만 계산(닫힌 동안 매 렌더 노드 순회 방지).

---

## 8. 검증 가드 + 토스트

*[Frontend-Design.md §11](./Frontend-Design.md)*

- **할 일**: 백엔드 `validate_graph` 규칙을 프론트 UX로 **미러링**한다(막기보다 **알려주기** 위주). 최종 게이트는 백엔드 422.
- **방법**:
  - [x] **실행 전 점검** — Run 버튼을 누를 때 Input 1개·Output 1개·Agent `label` 고유/비지 않음·`model` 필수를 한 번 점검해 문제 목록을 보여주고, 통과해야 `start` 호출(서버 왕복 전에 거른다).
  - [x] **422 안전망** — 그래도 422가 나면 응답 `detail`(한국어)을 **토스트로 그대로** 표시. ⚠ `detail`이 **문자열/배열 2형태**라 헬퍼에서 둘 다 처리([§5-1](./Frontend-Design.md)).
  - [x] **패널/팔레트 가드 재확인** — 2번째 Input/Output 비활성(4단계)·label 중복·model 미선택 빨간 안내(5단계)가 **실행 버튼 비활성**과 연결돼 있는지.
- **검증**: 잘못된 그래프(Output 없음 등)·잘못된 입력(number 자리에 글자)에 **친절한 한국어 안내**가 뜨고, 서버 422 메시지도 토스트로 보인다.

> ✅ **구현 메모(8단계 — 설계와 달라진 점)**: ⓐ ⚠ **"잘못된 입력(number 자리에 글자)" 검증은 v3에선 무관** — 입력이 `inputSchema` 타입 폼 → **자유 텍스트 한 칸**으로 단순화돼 타입 변환(`coerceInputs`) 대상 자체가 없다(`Playground`는 `{[RUNTIME_INPUT_KEY]: inputText}` 한 덩어리만 전송). 그래서 8단계는 **그래프 구조 점검**으로 좁혔다. ⓑ **422 안전망은 7단계에서 이미 완성** — `handleRun`의 `catch`가 `toast.error(toMessage(err))`를 부르고 `toMessage`(`lib/utils.ts`)가 `detail`의 **문자열/배열 2형태를 모두** 처리한다(이번 단계 코드 변경 0, 동작만 재확인). ⓒ **신규 작업 = 실행 전 점검 하나** — 백엔드 `graph.py:validate_graph`를 미러링한 순수 함수 **`editor/validateGraph.ts`**(`AppNode[]`→문제 한국어 배열, 빈 배열=통과)를 추가. `isAgentNode`·label 빈값(trim)·중복(raw 비교) 판정은 **AgentPanel·백엔드와 동일 기준**으로 맞췄다(중복 로직 아닌 같은 규칙의 미러). ⓓ 설계 §11이 처방한 그대로 **인라인 문제 목록 + 실행 버튼 비활성**으로 표면화 — `Playground`가 `nodeLabels`와 **같은 `open` 가드**로 `problems`를 파생(닫힌 동안 노드 순회 0), 문제가 있으면 실행 버튼 위에 옅은 빨강 목록을 띄우고 `disabled={starting || problems.length > 0}`로 막는다. ⓔ **`handleRun`엔 그래프 점검을 따로 넣지 않음** — 버튼 비활성이 곧 "통과해야 start 호출" 게이트라 중복 가드 제거(원칙 ②·③). `pipelineId===null`/`isDirty()` 토스트는 '저장 상태' 안내라 성격이 달라 그대로 둠(버튼은 켜둬 클릭 시 "먼저 저장하세요"로 안내). ✅ `tsc -b`+`vite build`+`eslint` 통과. ⚠ **브라우저 E2E(Output 삭제→비활성·이름중복→안내·고치면 활성)는 사용자 확인 권장**.

---

## 9. (백엔드) `GET /api/runs` — ✅ 완료 (선행 백엔드)

*[Frontend-Design.md §5-5](./Frontend-Design.md) · [TODO.md](./TODO.md)*

- [x] **로그 목록용 read-only 엔드포인트** — `app/schemas.py`에 `RunSummary` + `app/runs.py`에 `list_runs`(`Run`⨝`Pipeline` join, 최신순, `?pipeline_id=` 필터). 라우트 `""`를 `/{run_id}`보다 **먼저** 선언. 소프트 삭제된 파이프라인 실행도 이력 보존.
- [x] **검증 완료** — `test_api_runs.py` 3개(목록·필터 / 소프트삭제 이력 보존 / 최신순 정렬), 전체 **54개 통과**.

> 프론트는 이 엔드포인트를 **10단계**에서 소비만 하면 됩니다(새 백엔드 작업 0).

---

## 10. 로그 화면 — 목록 + 상세

*[Frontend-Design.md §10-2·§3·§9](./Frontend-Design.md)*

- **할 일**: 실행 이력 목록(`/runs`)과 한 실행 상세(`/runs/:runId`)를 붙인다. 상세는 **7단계의 `RunView`를 재사용**(중복 0).
- **방법**:
  - [x] **`pages/LogsPage.tsx`** — loader=`listRuns`(필요 시 `?pipeline_id=`). shadcn **Table**(파이프라인명·상태 뱃지·시작시각·소요(끝-시작)·토큰·비용). 시각은 `formatUtc()`(§5-1). 행 클릭→`/runs/:runId`. 빈 상태 안내([§10-2](./Frontend-Design.md)).
  - [x] **`pages/RunDetailPage.tsx`** — loader=`getRun`(since 없이 전체) → `<RunView/>`를 **전체화면**으로 재사용. ⚠ 아직 `running`인 run을 열었다면 그때만 `useRunPolling(runId)` 재사용(`onDelta` 없이 → glow만 빠지고 결과는 정상 — [§9](./Frontend-Design.md)).
  - [x] **에디터 연결** — Toolbar에 "이 파이프라인 실행 기록" → `/runs?pipeline_id={현재 id}`. Playground(실행 서랍) 안 "전체화면으로 보기" → `/runs/:runId`.
- **검증**: `/runs` 목록에서 행을 클릭하면 실행 상세가 전체화면으로 보인다(끝난 실행을 URL로 다시 열기 가능). ✅ `tsc -b`+`vite build`+`eslint` 통과. ⚠ **브라우저 E2E(실행 기록 표·행 클릭→상세·URL 재방문)는 백엔드 기동 후 사용자 확인 권장**.

> ✅ **후속 보완(로그 상세 — 이름 박제 + 입력값 노출)**: 상세 화면의 "노드별 결과"가 UUID로 보이고 입력값이 안 보이던 문제 해결. ⚠ **현재 그래프로 번역하지 않는다**(로그=과거 기록인데 그 사이 이름 변경·노드 삭제가 일어나면 옛 실행을 왜곡) → **실행 '그 순간'의 이름을 그 실행의 이벤트에 박제**한다. (백엔드) `graph.py`에 `node_label`(data.label > 타입기본값 > id) + `NODE_TYPE_LABELS`, `executor.py`가 모든 노드 이벤트에 `label`을 실어 보냄(`emit_state` 래퍼), `schemas.py` `NodeState`+`label`·`RunStatusResponse`+`inputs`, `runs.py get_run`이 `run.inputs`를 응답에 포함. (프론트) `types.ts` 동기화, `RunView`가 노드 이름을 `node.label ?? nodeLabels ?? id`로 표시 + 맨 위 "입력" 블록(`run.inputs`). DB 변경 0(이벤트 `data`는 JSON·`inputs`는 기존 컬럼). ⚠ **이 보완 전에 끝난 옛 실행은 라벨이 기록돼 있지 않아 계속 id로 보인다**(새 실행부터 이름 표시). 백엔드 테스트 38개 통과.
>
> ✅ **구현 메모(10단계 — 설계와 달라진 점)**: ⓐ **shadcn `Table` 신규 설치**(유일한 미설치 부품) — 목록을 카드가 아닌 표로(파이프라인명·상태·시작·소요·토큰·비용). ⓑ **소요시간 헬퍼 `formatDuration`(`lib/utils.ts`)** 추가 — 끝-시작(둘 다 naive UTC). `formatUtc`의 "Z 붙이기"를 모듈 내부 `toUtc`로 빼 **둘이 공유**(중복 0). `finished_at`이 null(실행 중)·음수(클럭 스큐)·파싱 불가면 "—". ⓒ **`runsLoader`가 `?pipeline_id=` 읽기**(`lib/routeData.ts`) — 경로 `:id`가 아닌 '쿼리'라 잘못된 값은 404 대신 **전체로 폴백**(`numericParam` 안 씀). ⓓ **행 클릭 이동은 `useNavigate`+`onClick`/Enter/`role="link"`/`tabIndex`** — `<tr>`을 `<Link>`로 깔끔히 감쌀 수 없어 onClick 관용구(접근성 포함). ⓔ **상세는 `RunView` 그대로 재사용** — 초기값은 loader(`getRun`)·404는 ErrorPage가 처리, `running`일 때만 `useRunPolling(initial.status==="running" ? run_id : null)`로 폴링(`live ?? initial`). 새 `useEffect` 0(원칙 ③ 유지). `nodeLabels`는 안 넘김 → 노드 id 폴백(캔버스가 없어 라벨 출처 없음, 설계대로). ⓕ **빈 상태 2분기** — `?pipeline_id=` 필터인데 0건이면 "전체 로그 보기" 탈출구. ⓖ **에디터 링크 2개** — Toolbar "실행 기록"(`pipelineId!==null`일 때만)·Playground "전체화면으로 보기"(`runId!==null`일 때만). ⓗ `router.tsx`의 `/runs`·`/runs/:runId`를 `Placeholder`→실제 페이지로 교체(미사용 `Placeholder` import 제거 — `components/Placeholder.tsx` 파일은 그대로 둠).

---

## 완료 정의 (MVP Done)

- [ ] 비개발자가 캔버스에서 **`Input → Agent → Output`** 을 직접 만들고(3·4·5단계),
- [ ] **저장**한 뒤(6단계),
- [ ] 입력을 넣고 **실행**하면 노드가 `running→done`으로 빛나고 **재질문 목록**이 생성되며(7단계),
- [ ] 잘못 만들면 **친절한 안내**가 뜨고(8단계),
- [ ] 지난 실행을 **로그 화면**에서 다시 본다(10단계).

> **향후(설계서 §15)**: Router(조건 분기)·Subflow(조립)·Loop(반복)·Tools(도구)는 **현재 구조 위에 노드 1개 + 패널 1개**씩 얹는 수준 — 캔버스·폴링·저장 구조는 그대로 재사용합니다. 실행 재생(seq 타임라인)·SSE 타이핑·페이지네이션도 필요해질 때 추가.
