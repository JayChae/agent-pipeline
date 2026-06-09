# agent-system 설계도 — 프론트엔드

이 문서는 `agent-system`의 프론트엔드(웹 화면) 코드가 **지금 실제로 어떻게 생겼는지**를 설명하는 설계도다. "무엇을 / 왜 / 어떻게"를 따라 읽으면 처음 보는 사람도 화면 한 장이 데이터를 어떻게 들고 와서 그리는지 알 수 있다.

형제 문서: [전체](index.md) · [백엔드](backend.md)

> 용어 한 줄 풀이
> - **React Router**: 주소(URL)에 따라 어떤 화면을 보여줄지 정하는 길잡이 라이브러리.
> - **loader / action**: 화면이 그려지기 *전에* 데이터를 미리 불러오는 함수(loader)와, 데이터를 *바꾸는* 함수(action). 화면 안에서 직접 불러오지 않는다.
> - **React Flow** (`@xyflow/react`): 노드(상자)와 엣지(선)를 드래그로 잇는 캔버스 라이브러리.
> - **노드(node)**: 캔버스 위의 상자 하나. 여기선 입력·에이전트·결과 3종.
> - **폴링(polling)**: 서버에 "바뀐 거 있어?"를 짧은 간격으로 반복해 물어보는 방식.

---

## 1. 화면 구성과 라우팅

### 무엇을

화면은 5종이다. 각 주소(경로)는 [router.tsx](../frontend/src/router.tsx)에서 "어떤 경로 → 어떤 화면 + 어떤 데이터 함수"로만 묶인다.

| 경로 | 화면 | loader / action |
| --- | --- | --- |
| `/` | 파이프라인 목록 [PipelinesPage.tsx](../frontend/src/pages/PipelinesPage.tsx) | `pipelinesLoader` · `deletePipelineAction` |
| `/editor/new` | 에디터(빈 캔버스) [EditorPage.tsx](../frontend/src/pages/EditorPage.tsx) | (없음) |
| `/editor/:pipelineId` | 에디터(저장된 그래프 복원) | `pipelineLoader` |
| `/runs` | 런 로그 목록 [LogsPage.tsx](../frontend/src/pages/LogsPage.tsx) | `runsLoader` |
| `/runs/:runId` | 런 상세 [RunDetailPage.tsx](../frontend/src/pages/RunDetailPage.tsx) | `runLoader` |

루트는 **path 없는 레이아웃 라우트**다. `errorElement`만 두어, 자식 화면의 loader가 실패(`throw`)하면 가장 가까운 이 errorElement인 공용 [ErrorPage.tsx](../frontend/src/pages/ErrorPage.tsx)가 대신 그려진다.

### 왜

데이터 로딩을 화면 안 `useEffect`가 아니라 라우터 loader에 맡기면, 화면이 그려지는 순간 이미 데이터가 손에 있다("로딩 중 → 빈 화면 → 데이터" 깜빡임이 사라진다). 그래서 [PipelinesPage.tsx](../frontend/src/pages/PipelinesPage.tsx)·[LogsPage.tsx](../frontend/src/pages/LogsPage.tsx)에는 `useEffect`가 한 개도 없고, 받은 데이터를 `useLoaderData()`로 읽기만 한다.

### 어떻게

데이터 함수의 실제 로직은 전부 [routeData.ts](../frontend/src/lib/routeData.ts)에 모여 있다. router.tsx는 "누가 어떤 함수를 쓰는지"만 가리킨다.

- **숫자 경로 가드**: `:pipelineId`·`:runId`는 `numericParam`을 거친다. 숫자가 아니면(예: `/editor/abc`) API에 `NaN`을 보내는 대신 `throw new Response(null, { status: 404 })`로 마감 → ErrorPage가 "찾을 수 없습니다"를 띄운다.
- **삭제 후 자동 갱신**: `deletePipelineAction`은 삭제만 하고 `return null`한다. `redirect`를 안 하므로 React Router가 같은 화면(`/`)의 loader를 **자동 재검증(revalidation)** 해 목록이 즉시 갱신된다. 실패하면 `toast.error(toMessage(err))`로 서버 메시지를 그대로 보여준다.
- **관대한 쿼리 폴백**: `runsLoader`는 `?pipeline_id=` 쿼리를 본다. 경로 `:id`와 달리 쿼리는 잘못돼도 404 대신 전체 목록으로 관대하게 폴백한다(`Number.isNaN` 검사). 빈 문자열 `""`은 `Number("")===0`이라 오작동하기 쉬워, `pid`가 falsy면 `undefined`(=전체)로 둔다.

전역 토스트는 라우트 *밖*([main.tsx](../frontend/src/main.tsx))에 둔다. 어떤 화면에서든(예: 삭제 action) 메시지를 띄울 수 있게 하기 위함이다.

---

## 2. 에디터 아키텍처

에디터는 가장 복잡한 화면이라 따로 본다. 전체 셸은 **툴바(상단) / 팔레트(좌) / 캔버스(중) / 속성 패널(우)** 4분할이다.

```
┌─────────────────────────────────────────────┐
│ Toolbar  (이름·설명·저장·플레이그라운드)        │
├─────────┬───────────────────────┬───────────┤
│ Palette │       Canvas          │ Property  │
│ (좌)    │       (중)            │  Panel(우)│
└─────────┴───────────────────────┴───────────┘
        모두 하나의 <ReactFlowProvider> 안
```

### 상태는 누가 들고 있나

[EditorPage.tsx](../frontend/src/pages/EditorPage.tsx) 안의 `Editor` 컴포넌트가 편집 상태를 **전부** 소유한다.

```tsx
const [nodes, setNodes, onNodesChange] = useNodesState<AppNode>(initialNodes);
const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(initialEdges);
const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
const dirty = useRef(false); // 변경됨 표시 — 화면에 안 그리므로 state가 아니라 ref
```

- `nodes`/`edges`는 React Flow가 주는 `useNodesState`/`useEdgesState` 훅으로 든다.
- 선택된 노드는 **id만** 들고(`selectedNodeId`), 객체는 그때그때 `nodes.find(...)`로 계산한다(별도 state로 중복 보관하지 않음).
- `dirty`(저장 안 된 변경 있음)는 화면에 안 그리므로 `useState`가 아니라 `useRef`다. ref라야 값을 **동기적으로** 바꿀 수 있어, 저장 직후 우리 `navigate`가 아래 이탈 경고(`useBlocker`)에 스스로 막히지 않는다.

이 `Editor`는 **단일 `<ReactFlowProvider>`** 로 감싼다. 이 Provider 안에서만 `useReactFlow()`(좌표 변환·`toObject` 등)가 동작하므로, 그걸 쓰는 `Toolbar`·`Canvas`·`Playground`가 모두 이 안에 들어 있어야 한다.

> **리마운트 경계 트릭**: `<Editor key={pipelineId ?? "new"}>`. 같은 라우트에서 `:pipelineId`만 바뀌면 React Router는 컴포넌트를 다시 마운트하지 않고 loader만 재실행한다. `key`를 id로 주면 id가 바뀔 때 새 인스턴스가 되어, `useState`로 한 번만 깔리는 그래프 seed가 새 파이프라인 것으로 다시 적용된다.

### Canvas는 완전 제어형 뷰

[Canvas.tsx](../frontend/src/editor/Canvas.tsx)는 자체 상태가 **없다**. `nodes`/`edges`를 props로 받아 그리기만 하고(컨트롤드), React Flow 전용 핸들러만 모은다.

- `onConnect`: 핸들끼리 이으면 `setEdges((eds) => addEdge(connection, eds))`로 엣지 추가.
- `isValidConnection`: 연결이 유효한지 **구조만** 검사(아래 §4).
- `onDrop`: 팔레트에서 떨군 노드 생성(아래 §4).

직접 `setNodes`/`setEdges`하는 경로(드롭·연결)는 `onNodesChange`를 거치지 않으므로, Canvas가 직접 `markDirty()`를 호출해 EditorPage에 변경을 알린다.

### nodeTypes는 반드시 모듈 스코프 const

[nodeTypes.ts](../frontend/src/editor/nodeTypes.ts)는 `node.type` 문자열을 그릴 컴포넌트로 잇는 지도다.

```ts
export const nodeTypes: NodeTypes = { input: InputNode, agent: AgentNode, output: OutputNode };
```

이것은 **모듈 스코프 상수**여야 한다. 컴포넌트 함수 *안에서* 만들면 매 렌더마다 새 객체가 되어 React Flow가 노드를 통째로 다시 그리고, 그게 또 렌더를 부르는 **무한 재렌더**가 난다.

`AppNode`는 세 노드 타입의 합집합이고, `isAgentNode(n)`는 Agent로 좁히는 타입 가드다(data를 읽으려면 좁혀야 한다).

### 이중 변형 경로 (핵심)

노드 data를 바꾸는 길이 두 개인데, **서로 다른 의도**라 일부러 분리돼 있다.

```
[사용자 편집]  patch → updateNodeData(id, patch)
              → onNodesChange(change "replace") 발생
              → handleNodesChange가 markDirty()  ← 더티(저장 대상)

[실행 글로우]  delta → 함수형 setNodes(nds => ... )   (onNodesChange 우회)
              → 더티 아님 → 저장 시 stripRuntimeFields가 떼어냄
```

- **사용자 편집**(패널에서 label·model 등 수정)은 `updateNodeData`를 거친다. 이는 `onNodesChange`에 `replace` 변경을 흘리고, `handleNodesChange`가 그걸 보고 `markDirty()`한다 → 영속(저장) 대상이 된다.
- **실행 글로우**(노드가 빛나는 status/output 반영)는 [EditorPage.tsx의 `applyGlow`](../frontend/src/pages/EditorPage.tsx#L85)에서 **함수형 `setNodes`** 를 쓴다. 함수형 set은 `onNodesChange`를 거치지 않으므로 그래프를 더티로 만들지 않는다("실행만 했는데 이탈 경고가 뜨던 문제"를 없앤다). 글로우로 넣는 키는 `status`/`output`뿐이며, 저장 직전 `stripRuntimeFields`가 떼어내 영속 그래프엔 안 남는다.

`handleNodesChange`는 변경 종류를 골라 더티를 찍는다: 선택(`select`)·측정(`dimensions`)은 편집이 아니라 제외하고, 그 외(이동·추가·삭제·`replace`)만 더티다.

> **이탈 경고**: `useBlocker`로 "더티인 채 다른 화면으로 이동"을 가로채 확인창을 띄운다. 새로고침·탭 닫기는 못 막는다(클라이언트 이동만 — 의도적으로 범위 밖).

> **실행 중 엣지 애니메이션**: 별도 state 없이 `nodes.some(n => n.data.status === "running")`에서 파생한다. 하나라도 실행 중이면 `displayEdges`의 모든 엣지에 `animated: true`를 입혀 "데이터 흐름"을 보여주고, 끝나면 자동으로 멈춘다.

---

## 3. 노드와 속성 패널

### 3종 노드 + 공통 껍데기

캔버스에 그려지는 노드는 3종이고, 모두 공통 껍데기 [NodeShell.tsx](../frontend/src/editor/nodes/NodeShell.tsx)를 얇게 감싼다. NodeShell이 아이콘·제목·상태 뱃지·연결 핸들을 한 곳에 모은다.

| 노드 | 파일 | 핸들 | 본체 요약 |
| --- | --- | --- | --- |
| 입력 | [InputNode.tsx](../frontend/src/editor/nodes/InputNode.tsx) | `hasSource`(출력만) | "시작 입력" |
| 에이전트 | [AgentNode.tsx](../frontend/src/editor/nodes/AgentNode.tsx) | `hasTarget`+`hasSource` | 모델 라벨 |
| 결과 | [OutputNode.tsx](../frontend/src/editor/nodes/OutputNode.tsx) | `hasTarget`(입력만) | "최종 결과 수집" |

핸들(Handle)은 입력=왼쪽(`target`), 출력=오른쪽(`source`) 한 개씩이다. 단일 핸들이라 id가 없어도 된다.

상태 뱃지(`StatusBadge`)는 `data.status`가 있을 때만 보인다. 편집 중(status 없음)엔 안 보이고, 실행 중에만 `running`/`done`/`error` 라벨·색이 나타난다. 라벨·색은 `RUN_STATUS_META`([constants.ts](../frontend/src/lib/constants.ts))를 RunView와 공유한다.

### node.data 모양

세 노드의 data 타입은 [types.ts](../frontend/src/lib/types.ts)에 있다. 백엔드가 읽는 키 그대로다.

```ts
type InputNodeData  = { status?; output? };                       // 설정 없음
type AgentNodeData  = { label; model; systemPrompt?; userPrompt?; tools?; status?; output? };
type OutputNodeData = { status?; output? };                       // 설정 없음
```

- **Agent만** 설정을 가진다: `label`(결과를 모을 때 쓰는 고유 키), `model`, `systemPrompt`, `userPrompt`, `tools`(켤 도구 id 배열).
- `status`/`output`은 **실행 중에만 폴링이 채우는 런타임 값**이라 전부 선택 필드다. 저장할 때 제거된다.
- Input과 Output은 모양이 같지만(둘 다 런타임 필드뿐) **별도 타입**으로 둔다. 노드 판별과 패널 디스패치가 `n.type` 태그에 기대므로, 하나로 합치면 타입 좁히기(narrowing)가 깨진다.

> ⚠ 세 data 타입은 모두 `interface`가 아니라 `type`이다. React Flow v12는 노드 data가 `Record<string, unknown>`을 만족하길 요구하는데, `interface`는 이를 자동 만족하지 못하고 `type` 별칭은 만족한다(공식 문서 권장).

### 속성 패널: 디스패처 + 3종 폼

[PropertyPanel.tsx](../frontend/src/editor/panels/PropertyPanel.tsx)가 "교통정리"다. 선택된 노드의 `type`을 보고 알맞은 폼을 고른다.

```tsx
if (isAgentNode(selected)) return <AgentPanel key={selected.id} ... />;
if (selected.type === "input")  return <InputPanel  key={selected.id} />;
if (selected.type === "output") return <OutputPanel key={selected.id} />;
```

- 선택된 노드 객체는 state로 두지 않고 `nodes.find(...)`로 계산한다(선택이 풀리거나 노드가 사라지면 자연히 `null`).
- `key={selected.id}`가 중요하다. 다른 노드를 고르면 패널이 **remount**되어 폼이 새 노드 값으로 리셋된다. `useEffect`로 동기화할 필요가 없다.

각 패널:
- [AgentPanel.tsx](../frontend/src/editor/panels/AgentPanel.tsx) — 핵심 폼. `label`·`model`(Select)·`systemPrompt`·`userPrompt`·`tools`(Switch 토글)를 편집한다. 모든 변경은 `updateNodeData(node.id, patch)` 한 통로로 나간다. label은 빈값(trim)·중복(raw 비교)을 즉시 검사해 빨간 hint를 띄운다. `onBlur`에서 label 앞뒤 공백을 떼어 저장 키에 공백이 새지 않게 한다(내부 공백은 보존).
- [InputPanel.tsx](../frontend/src/editor/panels/InputPanel.tsx)·[OutputPanel.tsx](../frontend/src/editor/panels/OutputPanel.tsx) — 설정이 없어 설명만 보여준다(`InfoPanel` 공유).
- [parts.tsx](../frontend/src/editor/panels/parts.tsx) — 패널들이 공유하는 작은 부품: `PanelBody`(제목+세로 레이아웃), `Field`(라벨+컨트롤+hint, error면 빨간색), `InfoPanel`(설명 전용).

> **모델 선택지**는 `MODEL_OPTIONS`([constants.ts](../frontend/src/lib/constants.ts))에 고정돼 있다. 값은 `"anthropic:..."`/`"openai-chat:..."` 형태여야 한다(백엔드 `build_agent`가 bare `"openai:"`를 거부한다 — 양면 계약).

---

## 4. 드래그앤드롭과 연결 규칙

### 드래그앤드롭으로 노드 만들기

새 노드는 [Palette.tsx](../frontend/src/editor/Palette.tsx)에서 캔버스로 끌어다 놓아 만든다(HTML Drag & Drop, 데스크톱 전제).

```
Palette.onDragStart                    Canvas.onDrop
  dataTransfer.setData(RF_DRAG_MIME, type)  →  getData(RF_DRAG_MIME)
                                               → screenToFlowPosition(...)  // 화면→캔버스 좌표
                                               → createNode(type, position)
                                               → setNodes([...nds, newNode]) + markDirty()
```

- 드래그가 노드 타입을 실어 나르는 통로는 `RF_DRAG_MIME = "application/reactflow"` 한 곳뿐이다([constants.ts](../frontend/src/lib/constants.ts)). 팔레트(`setData`)와 캔버스(`getData`)가 같은 문자열을 써야 하므로 상수 한 곳에 둔다.
- 떨군 화면 좌표는 `screenToFlowPosition`으로 캔버스 좌표로 바꾼다(Provider 안이라야 동작).
- 드롭을 받으려면 `onDragOver`에서 `preventDefault()`가 필수다(없으면 `onDrop`이 아예 안 뜬다).
- 새 노드 1개는 `createNode(type, position)`([constants.ts](../frontend/src/lib/constants.ts))가 만든다. id·type·position·기본 data를 한데 묶는 유일한 통로다. id는 `newId()`([utils.ts](../frontend/src/lib/utils.ts))로 만든다(`crypto.randomUUID` + 평문 HTTP 폴백).

### single 타입 이중 방어

입력·결과는 파이프당 **1개**만 허용한다(`NODE_META[type].single`). 이를 두 겹으로 막는다.

1. **팔레트 비활성**: `disabled = single && takenTypes.has(type)`이면 카드를 못 끌게 한다(`draggable={!disabled}`, 흐리게 표시).
2. **onDrop 재확인**: 그래도 떨궈지면(드래그 소스 위조 등) Canvas `onDrop`이 `NODE_META[type].single && getNodes().some(...)`로 한 번 더 막는다.

`/editor/new`는 시작 시 입력 1개+결과 1개를 미리 깔아둔다(`createSeedNodes`).

### 연결 규칙

연결의 적법성은 두 층으로 나뉜다.

- **타입 적법성은 핸들 존재로 표현한다.** Input엔 입력 핸들(`hasTarget`)이 없고 Output엔 출력 핸들(`hasSource`)이 없으므로, "결과 → 입력" 같은 잘못된 방향은 애초에 이을 핸들이 없어 만들어지지 않는다.
- **구조 규칙은 `isValidConnection`이 본다([Canvas.tsx](../frontend/src/editor/Canvas.tsx)):** 자기 자신 연결(self-loop) 차단 + 사이클(역방향) 차단. React Flow 공식 prevent-cycles 패턴으로, target에서 출발해 source에 닿으면 사이클이 생기므로 막는다. 항상 `getNodes()`/`getEdges()`로 최신 그래프를 읽어 stale closure를 피한다.

### 실행 전 점검 (클라이언트 미러)

[validateGraph.ts](../frontend/src/editor/validateGraph.ts)는 백엔드 `validate_graph`를 화면용으로 미러링한 **사전 점검**이다. 위반 항목을 친절한 한국어 한 줄씩 배열로 돌려준다(빈 배열 = 통과). 막는 게 목적이 아니라 서버 왕복 전에 미리 알려주는 UX이고, 최종 게이트는 여전히 백엔드 422다.

검사 항목:
1. 입력·결과 각각 정확히 1개(노드 0개도 여기서 자연히 걸린다).
2. Agent label — 빈값(trim) / 중복(raw 비교). **빈 label은 백엔드가 단일이면 허용하지만, 프론트는 일부러 더 엄격히 막는다**(AgentPanel과 같은 기준 — mirror 버그가 아니다).
3. Agent model 미선택.

tool id는 **일부러 검사하지 않는다.** 토글 UI(AgentPanel)는 `TOOL_OPTIONS`의 유효한 id만 만들 수 있어 UI 조작으로는 잘못된 id가 안 생긴다. 옛·가져온 그래프의 어긋난 id만 위반인데, 그건 백엔드 `validate_graph`가 실행 시 막는다(여기에 dead check를 두지 않는다).

---

## 5. 데이터 레이어와 폴링

### api.ts — 유일한 네트워크 레이어

[api.ts](../frontend/src/lib/api.ts)는 프로젝트에서 **axios를 쓰는 단 한 곳**이다. 모든 백엔드 호출은 여기를 거치고, 화면(loader/action)은 이 래퍼 함수만 부른다.

```ts
export const http = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || "http://localhost:8000" });
http.interceptors.response.use((res) => res.data); // .data만 꺼내 언래핑
```

- `baseURL`은 `||`(`??` 아님)로 빈 문자열도 기본값으로 떨어지게 한다.
- 인터셉터가 응답에서 `.data`(실제 본문)만 꺼낸다. 그러면 axios 타입(`AxiosResponse`)과 한 줄 어긋나는데, 그 어긋남을 `request<T>` 헬퍼 한 곳에서만 `as unknown as`로 흡수한다. 덕분에 아래 래퍼들은 정상 타입 검사를 받는다(오타가 컴파일 에러로 잡힌다).

엔드포인트 래퍼:

| 함수 | 호출 |
| --- | --- |
| `listPipelines()` / `getPipeline(id)` | `GET /api/pipelines` · `/{id}` |
| `createPipeline(body)` / `updatePipeline(id, body)` | `POST` · `PUT /api/pipelines` |
| `deletePipeline(id)` | `DELETE /api/pipelines/{id}` |
| `startRun(body)` | `POST /api/runs/start` → `{ run_id }` |
| `getRun(id, since=-1)` | `GET /api/runs/{id}?since=cursor` |
| `cancelRun(id)` | `POST /api/runs/{id}/cancel` |
| `listRuns(pipelineId?)` | `GET /api/runs` (+선택적 `?pipeline_id=`) |

에러 메시지는 `toMessage(err)`([utils.ts](../frontend/src/lib/utils.ts))가 FastAPI의 두 가지 detail 모양(문자열 / 검증 배열)을 사람이 읽을 한 줄로 바꿔 토스트에 띄운다.

### useRunPolling — 프론트의 유일한 useEffect/setInterval

[useRunPolling.ts](../frontend/src/lib/useRunPolling.ts)는 프로젝트에서 **`useEffect`/`setInterval`을 쓰는 단 한 곳**이다(실행 진행을 실시간으로 따라가는 폴링). SSE(서버 푸시)가 아니라 ~1초 폴링이다.

```
매 1초마다 tick:
  if (inflight) return;                       // ① 직전 요청이 안 끝났으면 건너뜀(중복 방지)
  data = await getRun(id, cursor);            // since=cursor → '바뀐 노드만'(델타)
  cursor = data.cursor;                       // 받은 cursor를 다음 since로
  onDelta?.(data.nodes);                      // ② 캔버스 글로우(에디터만)
  setRun(prev => 같은 run이면 nodes 누적 병합) // ③ run.nodes를 '항상 전체'로 유지
  if (status === "done" | "error") 정지
catch: clearInterval + status:"error"로 마감   // 무한 재시도 안 함
```

핵심 규칙:

- **inflight 가드**: 응답이 1초보다 느릴 때 tick이 겹쳐 `cursor`가 경합하지 않게 한다.
- **델타 누적 → 항상 full node map**: 서버는 since 이후 *바뀐 노드만* 준다. 이걸 `{ ...base?.nodes, ...data.nodes }`로 누적해 `run.nodes`를 항상 전체로 유지한다. `prev?.run_id === data.run_id`일 때만 병합하므로, runId가 바뀐 직후 첫 틱이 옛 실행 잔상을 물려받지 않는다.
- **정지 조건**: `done`/`error`면 멈춘다. 그리고 **폴링 실패(네트워크·404 등)도 그냥 정지**하고 합성 `error`로 마감한다 — 안 그러면 1초마다 무한 재시도하고 `running`이 안 풀려 서랍이 안 닫힌다.
- **onDelta(선택)**: 에디터(Playground)만 넘긴다. 넘기면 캔버스 글로우에 쓰이고, 캔버스가 없는 상세 페이지는 안 넘겨 결과만 갱신한다.

반환값 `run`은 누적된 전체 상태이고, 캔버스 글로우는 `onDelta` 콜백으로 따로 처리한다.

### 실행 입력은 자유 텍스트 한 덩어리

실행 입력에는 스키마·검증·여러 필드가 **없다.** [Playground.tsx](../frontend/src/editor/Playground.tsx)가 textarea 한 칸의 텍스트를 약속된 키 `RUNTIME_INPUT_KEY = "input"`에 담아 그대로 보낸다.

```ts
await api.startRun({ pipeline_id: pipelineId, inputs: { [RUNTIME_INPUT_KEY]: inputText } });
```

이 키 값은 백엔드 `graph.py`의 `RUNTIME_INPUT_KEY`와 일치해야 한다(양면 계약 — 한쪽만 바꾸면 빈 입력으로 조용히 실행된다).

### 저장 직전 그래프 청소

[Toolbar.tsx](../frontend/src/editor/Toolbar.tsx)의 저장은 `toObject()`로 현재 그래프를 통째로 꺼낸 뒤 `stripRuntimeFields`([utils.ts](../frontend/src/lib/utils.ts))로 청소한 다음 POST/PUT한다. `stripRuntimeFields`는 영속 그래프에 **설계만** 남긴다(순수 함수, 원본 불변):

- 노드 `data.status`/`output` (실행 런타임 값) 제거
- 노드 `data`의 **레거시 죽은 키**(`LEGACY_DATA_KEYS = inputSchema·sampleInputs·outputSchema·fieldId·retries`) 제거 — 옛 그래프에만 남아 있고 백엔드가 안 읽는 키라 함께 떼어내 JSON을 깨끗이 한다. (기능이 아니라 청소 대상일 뿐이다.)
- 노드 레벨 `selected`/`dragging`(일시 UI 상태) 제거 → 다시 열 때 유령 선택 방지
- 엣지 `animated`(실행 중에만 켜는 시각 효과) 제거

저장은 새 파이프라인이면 `createPipeline`(POST), 기존이면 `updatePipeline`(PUT)한다. 생성 직후엔 새 id로 `navigate`해 loader가 다시 불러오며 화면이 "저장된 상태"가 된다(`clearDirty()`를 먼저 호출해 이탈 경고에 막히지 않게 한다).

---

## 6. 런 모니터 렌더

### RunView — 단일 렌더러

[RunView.tsx](../frontend/src/run/RunView.tsx)는 실행 결과를 그리는 **단 하나의** 컴포넌트로, 에디터의 Playground 서랍과 상세 페이지([RunDetailPage.tsx](../frontend/src/pages/RunDetailPage.tsx)) 양쪽이 똑같이 재사용한다(중복 0). 입력은 폴링이 누적한 `RunStatusResponse` 하나(+ 선택적 라벨 매핑).

화면 구성:

- **상태 배지 + 서버 합계**: `total_tokens`/`total_cost`는 **서버 필드만** 쓴다. 노드들을 직접 재합산하지 않는다(서버가 `done` 이벤트마다 Run에 누적해 둔 값이 진실).
- **입력 블록**(`showInputs`일 때만): 상세 페이지만 켠다(에디터엔 입력 textarea가 따로 있어 중복 방지).
- **최종 결과**: `run.status`로 분기해 읽는다.
  - `done` → `final_result`는 `{ [agentLabel]: 결과 }`(Output에 직접 연결된 Agent만).
  - `error` → `final_result`는 `{ partial, failed_node }`. 에러 메시지·멈춘 지점·그때까지의 부분 결과를 보여준다.
  - `running` → "실행 중입니다…".
- **노드별 결과 카드**: 누적된 `run.nodes` 전체를 카드로 그린다. 카드마다 상태 배지, `message`(에러 사유), `output`, 그리고 `tool_calls`가 있으면 **기본 접힌 `<details>`** 로 도구 호출 내역(인자·반환)을 보여준다. 답변 텍스트가 주인공이고 도구 내역은 부가라 접어 둔다.

> **노드 제목 fallback**: `node.label ?? nodeLabels?.[id] ?? id`. ① 실행 당시 박제된 이름(`node_label`) → ② 에디터 캔버스가 넘긴 매핑(`nodeLabels`) → ③ 그래도 없으면 노드 id(옛 실행). 상세 페이지는 캔버스가 없어 `nodeLabels`를 안 넘기므로 ①·③에 의존한다.

> `NodeState`(types.ts)는 백엔드 응답에서 `extra="ignore"`로 걸러진 필드만 담는다. 즉 백엔드가 새 필드를 emit해도 프론트 `NodeState`에 선언돼 있어야 화면까지 도달한다.

### Playground 실행 흐름

```
[플레이그라운드] 버튼 → 서랍 열림(Sheet, modal=false)
  입력 텍스트 작성
  [실행하기] → handleRun
    pipelineId null?  → "먼저 저장하세요"
    isDirty()?        → "먼저 저장하세요"   (백엔드는 '저장된' 그래프를 실행)
    clearGlow()       → 이전 글로우 잔상 청소
    startRun(...) → setRunId(run_id)
      → useRunPolling 시작 → applyGlow로 캔버스 노드가 실시간으로 빛남
  [취소] → cancelRun → 폴링이 status:"error"(사유 "취소")로 마감
```

서랍은 **비모달**(`modal=false`)이라 캔버스가 흐려지지 않고 노드가 빛나는 걸 옆에서 본다. 실행 중엔 닫기를 막고(`showCloseButton={!running}`, `onInteractOutside` 차단), 닫을 때 `clearGlow()`로 뱃지를 청소해 편집 모드로 돌아간다.

> **폴링은 Sheet 바깥에 둔다.** `useRunPolling`(runId)은 Playground 최상위에 있다. Sheet는 닫히면 내용이 unmount되어 폴링이 끊기기 때문이다. Playground는 Toolbar 안이라 서랍 열림과 무관히 살아 있다.

> **실행 전 점검 목록**은 서랍이 열렸을 때만(`open ? validateGraph(getNodes()) : []`) 계산한다. 문제가 하나라도 있으면 목록을 보여주고 실행 버튼을 비활성으로 막는다. `getNodes()`는 구독이 아니라 스냅샷이지만, Playground가 nodes 주인(EditorPage)의 메모이즈 안 된 자식이라 패널 수정 시 함께 재렌더되어 목록이 갱신된다.

상세 페이지는 살짝 다르다. loader로 초기값을 받고, **아직 `running`일 때만** 폴링한다(`useRunPolling(status === "running" ? run_id : null)`). 끝난 실행을 열면 `null`이 들어가 훅이 즉시 early-return해 폴링하지 않는다.

---

## 7. 프론트 함정 체크리스트 + 디자인 시스템

### 함정 체크리스트

처음 만지면 조용히 깨지기 쉬운 지점들이다(에러가 안 뜨고 그냥 안 된다).

- **`@xyflow/react` CSS import 필수** — [main.tsx](../frontend/src/main.tsx)의 `import '@xyflow/react/dist/style.css'`가 없으면 노드가 아예 안 보인다.
- **`nodeTypes`는 모듈 스코프 const** — 렌더 안에서 만들면 무한 재렌더(§2).
- **React Flow 훅은 `<ReactFlowProvider>` 안에서만** — `useReactFlow`(`toObject`·`screenToFlowPosition`·`updateNodeData`)를 쓰는 Toolbar·Canvas·Playground는 전부 Provider 안에 있어야 한다.
- **node.data는 불변(새 객체)** — 글로우/편집 모두 `{ ...n.data, ... }`로 새 객체를 만든다. 고정 객체를 공유하면 한 노드의 변경이 다른 노드로 샌다(`NODE_DEFAULTS`를 함수로 둔 이유도 같다).
- **노드 안 input/textarea엔 `nodrag`** — (현재 캔버스 노드는 표시 전용이라 편집 입력이 없지만) 노드 내부에 입력칸을 넣을 땐 React Flow가 드래그로 가로채지 않게 `nodrag` 클래스가 필요하다.
- **핸들이 여러 개면 고유 id 필요** — 지금은 노드마다 입력/출력 핸들이 한 개씩이라 id가 없다. 한 노드에 핸들을 여럿 두는 순간 각 핸들에 고유 id가 있어야 연결이 어긋나지 않는다.
- **폴링은 변한 노드만** — `since=cursor`로 델타만 받아 누적한다. 매번 전체를 받지 않는다(§5).
- **터치 미지원** — 드래그앤드롭은 HTML Drag & Drop 기반이라 데스크톱 전제다.

### 디자인 시스템

색·타입·간격 토큰은 [frontend/DESIGN.md](../frontend/DESIGN.md)의 `@theme` 토큰을 따른다. 코드에 보이는 `bg-surface`·`text-ink`·`text-steel`·`brand-green`·`status-running/done/error` 등이 그 토큰이다. 브랜딩 영역이라 본문에선 링크만 남긴다.
