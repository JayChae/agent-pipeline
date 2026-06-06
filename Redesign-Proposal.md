# agent-system 범용화 재설계 제안서

> **분석 → 제안** 문서입니다. 아직 **코드를 바꾸지 않았습니다.** 읽어 보시고, §9의 결정 6가지를 골라 주시면 그때 구현을 시작합니다.
> 톤은 [Architecture.md](./Architecture.md)를 따르되, **코딩 입문자도 이해할 수 있게** 풀어 썼습니다.

| 항목 | 내용 |
| --- | --- |
| 작성일 | 2026-06-06 |
| 목표 | 질문지 전용 → **어떤 업무든** 설계 가능한 범용·조립가능·프로덕션 워크플로우 엔진 |
| 한 줄 결론 | **`execute()` 엔진은 안 건드린다.** 그 위에 "범용 입력 → 라우터 → 서브플로우 → 트리거"를 **한 번에 하나씩** 얹는다 |
| 근거 | 멀티 에이전트 설계(연구 3 + 독립 설계 3 + 적대적 검증 3 + 통합 1). Pydantic AI·React Flow·경쟁 제품(n8n·Dify·Rivet·Langflow) 공식문서 확인 |

---

## ✅ 결정 확정 (2026-06-06) — 이게 최종 합의

§9의 6가지 질문이 모두 답변되었습니다. **MVP는 "범용화"에만 집중**하고, 나머지는 *나중에 확장*하되 **지금 그 확장을 막지 않게** 설계합니다.

| # | 질문 | 결정 |
| --- | --- | --- |
| 1 | 라우터 분기·Router 노드 | **나중** (Phase 2 보류) |
| 2 | 루프(재질문↔재추출) | **나중** (Phase 5 보류) |
| 3 | 프로덕션 워커 | **단일 프로세스** (다중 워커 보류) |
| 4 | 입력 타입 종류 | **5종으로 시작** — `text`/`paragraph`/`number`/`boolean`/`json`. file·select는 나중(단어 하나 추가라 안 막힘) |
| 5 | 사용 기기 | **데스크톱** (터치 DnD 대비 불필요) |
| 6 | 라우터 vs 서브플로우 순서 | **둘 다 나중.** 대신 **MVP를 이들로 확장 가능하게 설계** |

**→ 확정 MVP 범위 (지금 할 일):**

1. **Phase 0 — deps 범용화** (§6): `NodeDeps`를 `{inputs, input_schema, upstream}`로 강등. 질문지 = `inputSchema` 한 인스턴스. **약 40줄, 새 노드 0, 새 라이브러리 0.**
2. **Phase 0+ — 확장 대비(동작 불변):** [executor.py:82-120](backend/app/executor.py#L82-L120) `run_node`의 if/elif를 `NODE_HANDLERS` 딕셔너리 디스패치로 리팩터 → 나중에 Router/Subflow/Loop 추가가 *"함수 1개 + 한 줄"*로 끝남. (동작은 100% 동일이라 안전.)

**나중으로 미룬 것** (MVP가 이들로 확장 가능하게 설계됨 — §3 불변식 5 + 위 NODE_HANDLERS 덕분에 **MVP를 다시 안 짬**): Phase 1 입력검증(422) → Phase 2 라우터 → Phase 3 서브플로우 → Phase 4 프로덕션(단일 워커) → Phase 5 루프 → Phase 6 도구 → Phase 7 프론트 에디터.

> **확장 보증의 핵심**: 입력 타입도, 새 노드도 전부 *`graph` JSON 안의 값*입니다. 추가는 DB 마이그레이션 없이 "허용 목록에 단어 추가 / 핸들러 함수 추가"로 끝나고, §3의 5가지 불변식을 깨지 않습니다. **그래서 지금 작게 시작해도 막다른 길이 아닙니다.**

---

## 0. 이 문서를 읽는 법 (3줄)

1. **§1~§2**: 지금 무엇이 "질문지 전용"인지(어디에 박혀 있는지)와, 그걸 푸는 핵심 한 문장.
2. **§4**: 당신이 준 질문 6가지에 **하나씩 정직하게** 답합니다(되는 것·안 되는 것·한계 포함).
3. **§6**: "한 PR = 한 개념"으로 쪼갠 **단계별 로드맵**. 가장 작은 첫 걸음(Phase 0)은 **약 40줄**입니다.

> ⚠️ **가장 중요한 발견**: 세 가지 독립 설계가 **거의 같은 골격**으로 수렴했습니다. 차이는 "한 번에 얼마나 많이 보여주느냐"뿐이었고, 적대적 검증에서 **세 안 모두 "입문자 친화성" 2/10**을 받았습니다. 이유는 설계가 틀려서가 아니라 **6개 기능을 한 덩어리로 제시**했기 때문입니다. 그래서 이 제안의 핵심은 *기능*이 아니라 **"쪼개는 순서"**입니다.

---

## 1. 지금 무엇이 "질문지 전용"인가 (코드로 확인)

범용화의 걸림돌은 딱 **한 곳에 모여** 있습니다. 바로 **데이터를 담는 통로(`NodeDeps`)가 "질문지"라는 단어를 알고 있다**는 점입니다.

[agent_factory.py:25-27](backend/app/agent_factory.py#L25-L27):

```python
@dataclass
class NodeDeps:
    questionnaire: list[dict]   # ← "질문지"가 타입 이름에 박혀 있음
    answers: dict[str, str]     # ← "답변"이 박혀 있음
    upstream: dict[str, dict | str] = field(default_factory=dict)
```

이 한 군데 때문에 아래가 전부 "질문지"에 묶입니다:

| 위치 | 무엇이 질문지 전용인가 |
| --- | --- |
| [agent_factory.py:86-100](backend/app/agent_factory.py#L86-L100) `inject_context` | `"[질문지와 답변]"` 블록을 만들어 LLM에 주입 |
| [graph.py:115-127](backend/app/graph.py#L115-L127) `build_deps` | `data["questionnaire"]`·`answers`를 읽어 `NodeDeps` 생성 |
| [schemas.py:15-16](backend/app/schemas.py#L15-L16) | `RunStartRequest.answers: dict[str, str]` |
| [runs.py:149](backend/app/runs.py#L149) | `inputs = {"answers": req.answers}` |

> **반대로, 좋은 소식**: 이 4곳 말고는 시스템이 이미 충분히 범용입니다. 실행 엔진([executor.py](backend/app/executor.py))·로그([runlog.py](backend/app/runlog.py))·폴링([runs.py](backend/app/runs.py))은 "질문지"를 전혀 모릅니다. 그래서 **범용화의 비용이 매우 쌉니다(약 40줄).**

---

## 2. 핵심 한 문장 (모든 결정의 토대)

> ### **"질문지는 특별한 게 아니라, 범용 입력의 한 가지 인스턴스다."**

지금: `Input` 노드가 *질문지*를 들고 있음.
바꾼 뒤: `Input` 노드가 **"입력 양식(input schema)"**을 들고 있고, **질문지는 그 양식의 한 종류**가 됨.

```
[지금]  Input{ questionnaire:[{id,question}], answers:{qid:text} }   ← 질문지만 가능

[제안]  Input{ inputSchema:[{id, label, type, required}], sampleInputs:{} }
         └ 질문지 파이프  = inputSchema:[{id:"q1", label:"사고 일시는?", type:"paragraph"}]
         └ 계약서 검토 파이프 = inputSchema:[{id:"contract", label:"계약서 본문", type:"paragraph"},
                                            {id:"party", label:"상대방", type:"text"}]
         └ 어떤 업무든    = inputSchema에 필드만 다르게 정의
```

이렇게 하면 `NodeDeps`가 더 이상 "질문지"를 모르고, **"입력 필드 모음"만** 압니다. 질문지 파이프라인은 *코드*가 아니라 *데이터(inputSchema 값)*로 표현됩니다. → **이것이 §6 Phase 0이고, 다른 모든 기능의 토대입니다.**

이 패턴은 우리가 만든 게 아니라 **업계 표준**입니다(연구로 확인): n8n의 *Execute Sub-workflow Trigger*, Dify의 *Start 노드(8가지 입력 타입)*, Flowise의 *Start 노드*가 전부 "시작 노드가 입력 스키마를 소유한다"는 같은 모양입니다.

---

## 3. 큰 그림 — "절대 안 건드리는 5가지" 위에 얹기

새 기능을 더할 때 **아래 5개 계약은 단계마다 절대 깨지 않습니다.** 이게 "미니멀하고 안전하게 진화"하는 비결입니다.

| # | 불변식 (seam) | 왜 중요한가 |
| --- | --- | --- |
| ① | `execute(graph, inputs, emit, model_override, timeout)` 시그니처 | 사람(에디터)·서비스(워커)가 같은 함수를 공유([executor.py:39](backend/app/executor.py#L39)) |
| ② | `emit(node_id, event, data)` 계약 | 로그·폴링·(나중에)SSE가 같은 모양을 공유 |
| ③ | LogEvent 3테이블([models.py](backend/app/models.py)) | 노드 상태/결과의 단일 진실원천 |
| ④ | 폴링 `GET /runs/{id}?since=` 계약 | 프론트가 의존하는 계약 |
| ⑤ | `topo_sort`(Kahn)·`validate_graph` 순수 함수 | 그래프 정렬의 의미 |

**모든 신기능은 이 5개를 깨지 않고, 다음 3가지 방식으로만 얹힙니다:**

- **값 레벨(value-level)**: `EXCLUDED`라는 특별한 값을 흘려보내 가지치기 → 라우터(§4-3).
- **실행 전 변환(pre-execute transform)**: 실행 직전 그래프를 펼치기(flatten) → 서브플로우(§4-2).
- **새 핸들러 한 개**: `run_node`에 분기 추가 → 새 노드 타입(§5).

---

## 4. 당신의 질문 6가지 — 정직한 답

### 4-1. 범용 입력 (목표 1) — ✅ 채택, 가장 작은 MVP

§2 그대로입니다. `NodeDeps`를 아래로 교체:

```python
@dataclass
class NodeDeps:
    inputs: dict[str, Any]        # {fieldId: value} — 질문지 답변은 이것의 한 종류
    input_schema: list[dict]      # [{id, label, type, required}] — Input 노드가 소유
    upstream: dict = field(default_factory=dict)   # ← 필드명·dataclass 유지(중요, 아래 주의)
```

- **입력 타입(MVP 제안 5종)**: `text` / `paragraph` / `number` / `boolean` / `json`. (Dify는 8종이지만 줄였습니다. file·select는 §9에서 결정.)
- **주의 ①**: `upstream` 필드명과 `@dataclass`를 **반드시 유지**해야 합니다. [executor.py:104](backend/app/executor.py#L104)의 `replace(deps, upstream=upstream)`가 그걸 씁니다. (검증에서 이 불일치가 잠재 버그로 지적됨.)
- **주의 ②**: [graph.py:12](backend/app/graph.py#L12)의 `question_id_of, question_text_of` import도 **함께 지워야** 합니다(안 쓰면 orphan).
- **타입 검증은 분리(Phase 1)**: "잘못된 타입 입력 거부"는 `/runs/start`에서 `jsonschema.validate` → **422 거부**입니다. 이건 출력 검증(ModelRetry)과 **메커니즘이 다릅니다**(재시도가 아니라 거부). MVP에는 안 넣어 diff를 최소화합니다.

---

### 4-2. 파이프라인을 컴포넌트로 조립·중첩 (목표 2) — ✅ 채택, 방식은 "flatten"

**Subflow 노드** = 저장된 파이프라인을 캔버스에 **접힌 박스 하나**로 끌어다 놓는 것. 데이터는 참조만:

```
Subflow 노드 data = { pipelineId: 7, label: "주소 정규화", inputMap: {...} }
```

**실행 방식 — 두 가지 후보 중 "flatten"을 추천합니다:**

| | (A) 재귀 실행 | (B) flatten = 실행 전 펼치기 ✅ |
| --- | --- | --- |
| 방법 | `execute` 안에서 자식 `execute`를 또 호출 | 실행 직전 자식 nodes/edges를 부모에 끼워넣어 **평범한 단일 DAG**로 만듦 |
| 폴링 | 자식 node_id가 부모와 충돌 → 접두사 처리 필요 | 자식 id에 `{subflowId}/` 접두사 → 자연히 격자화 |
| 토큰 합산 | 자식 토큰을 손으로 합쳐야(`usage=ctx.usage` 함정) | 자식 Agent가 독립 노드로 각자 emit → [runlog.py:32-37](backend/app/runlog.py#L32-L37)이 **자동 합산** |
| 엔진 변경 | run_node 분기 + emit 접두사 + 메트릭 보정 | `execute` 첫 줄에 `graph = flatten_graph(...)` **한 줄** |

```python
# executor.py:50 validate_graph 직전 단 한 줄
graph = flatten_graph(graph, load_pipeline)   # Subflow → 자식 nodes/edges로 치환
```

- `flatten_graph`는 **순수 함수**입니다(DB를 모름). `load_pipeline`은 DB 접근이라 `execute`의 **선택 인자**로 주입 → 엔진의 "DB를 모른다"는 순수성 유지. CLI·테스트는 미주입 시 그냥 no-op.
- **안전핀 필수**: `MAX_SUBFLOW_DEPTH`(예: 5) + 방문한 `pipelineId` 집합으로 **순환 호출 탐지**(A가 B를 부르고 B가 A를 부르는 무한 재귀 방지).
- **IO 계약의 단일 진실원천(SSOT) = 자식 Input 노드.** 부모는 `pipelineId`만 들고, 프론트는 `GET /api/pipelines/{id}/io`로 자식 입력 스키마를 가져와 매핑 UI를 그립니다. (스키마를 부모에 복제하면 자식이 바뀔 때 어긋남 — n8n 실제 버그 #14648.)
- **React Flow 사실**: React Flow에는 "다른 그래프를 1개 노드로 실행"하는 기능이 **없습니다**(연구 확인). `parentId`는 *시각적 그룹*일 뿐 실행 단위가 아닙니다. 그래서 "참조만 박은 커스텀 노드 + 백엔드 flatten"이 정석입니다.

---

### 4-3. 라우터(조건 분기)와 루프 — ⚠️ 정직하게 답합니다 (당신 질문의 핵심)

당신의 예시("추출 → 충분하면 완료, 부족하면 재질문 에이전트로")는 사실 **두 개의 다른 문제**입니다. 섞으면 안 됩니다.

#### (가) 조건 분기 = ✅ 가능 (Router 노드 + EXCLUDED 값) — topo_sort 안 깨짐

"충분하면 A, 부족하면 B" 같은 **갈림길**은 **됩니다.** 방법은 Rivet이라는 도구가 쓰는 **`control-flow-excluded` 패턴**입니다:

```
                  ┌─(충분)→ 완료 에이전트 → Output
추출 에이전트 → Router ┤
                  └─(부족)→ 재질문 에이전트 ┘   (선택 안 된 가지는 EXCLUDED로 가지치기)
```

- Router 노드가 출구(handle)를 고르면, **선택 안 된 출구로 나가는 엣지**를 `excluded_edges`에 표시.
- 그 가지의 하류 노드들은 자동으로 건너뜀(`skipped`). **순서(topo_sort)는 그대로, 값만 가지치기** → ⑤ 불변.

> 🛑 **검증이 잡아낸 함정 3가지** (세 설계 모두 "gather_upstream에 1줄만 추가"라고 *과소평가*했습니다 — 실제로는 약 40줄):
> 1. **`EXCLUDED`를 `None`보다 먼저 검사해야 함.** `EXCLUDED = object()`는 `is not None`을 **통과**합니다. 안 거르면 [agent_factory.py:99](backend/app/agent_factory.py#L99)의 `json.dumps(out)`에서 **터집니다.**
> 2. **건너뛰기 규칙을 "활성 입력 0개"로 쓰면 Input 노드가 죽습니다.** Input은 들어오는 엣지가 원래 0개(indegree 0)라서요. 규칙은 반드시 **"들어오는 엣지가 1개 이상 있는데 그게 전부 비활성일 때만"** 이어야 합니다.
> 3. **현재 코드는 `sourceHandle`(어느 출구)을 전혀 안 읽습니다**([graph.py:107-110](backend/app/graph.py#L107-L110), grep 0건). 그래서 Router는 "생산자 측 엣지 마킹 + 소비자 측 핸들 인지 + 루트 예외 술어"의 **3-파트 변경**입니다. 작지만 "1줄"은 거짓입니다 — 테스트를 먼저 박고 가야 합니다.

#### (나) 루프(재질문 → 재추출 → 재판정 → 반복) = ⚠️ "되돌아가는 엣지"로는 **불가능**

캔버스에서 화살표를 거꾸로 그려서 "다시 추출로" 돌리는 건 **안 됩니다.** 이유:

- 현재 `topo_sort`([graph.py:88-90](backend/app/graph.py#L88-L90))는 **사이클(고리)이 있으면 ValueError로 죽습니다.** 우리 엔진은 엄격한 DAG 전용입니다.
- **어떤 상용 제품도 자유 사이클을 허용하지 않습니다**(연구 확인: n8n·Dify·Rivet 모두). 무한 반복 + 비용 폭발 위험 때문입니다.

**대신**, 루프는 **전용 `Loop` 노드 + 필수 `maxIterations`**로 모델링합니다(경계 있는 반복):

```python
for i in range(data["maxIterations"]):           # 최대 N회 (무한 방지 안전핀)
    out = await execute(body_graph, current_inputs, prefixed_emit)
    if satisfies(out, data["until"]):  break      # "충분" 신호 나오면 종료
    current_inputs = remap(out)                   # 부족 → 입력 갱신 후 다시
```

> 🛑 **검증이 잡아낸 함정 2가지**:
> - **`timeout`은 루프 횟수 상한이 아닙니다.** [runs.py:59](backend/app/runs.py#L59)의 timeout은 *노드 1회* wall-clock 상한 → `maxIterations`를 **따로** 반드시 둬야 무한 루프를 막습니다.
> - **`ModelRetry` ≠ 루프.** [agent_factory.py:102-110](backend/app/agent_factory.py#L102-L110)의 `output_validator`+`ModelRetry`는 *한 에이전트가 자기 출력을 다시 시도*하는 것(기본 1회 cap)입니다. "충분한가" **게이트**는 이게 담당하고, *에이전트를 건너 다시 재질문하는 루프*는 `Loop` 노드의 `while`가 담당합니다 — 혼동 금지.

**결론**: 당신 아이디어는 **유효합니다.** 단 (가)분기는 빨리(Phase 2), (나)루프는 안전핀 때문에 맨 나중(Phase 5)으로 둡니다.

---

### 4-4. Pydantic AI 도구/함수 호출 (목표 5) — ✅ 채택, 단 "Tool 노드"는 안 만듦

**Tool을 새 노드 타입으로 만들지 않습니다.** Pydantic AI 정석대로 **도구는 Agent에 붙입니다**(노드 타입 폭발 방지). Agent 노드 data에 선택 필드 하나만 추가:

```python
# Agent 노드 data
{ ..., "tools": ["search_db", "send_email"] }   # 도구 ID 목록

# build_agent 안에서 레지스트리에서 찾아 attach
TOOL_REGISTRY = {"search_db": ..., "send_email": ...}   # ← 개발자가 코드로 등록
for tid in data.get("tools", []):
    agent.tool(TOOL_REGISTRY[tid])              # @agent.tool, ctx.deps 접근 가능
```

- **역할 분담이 깔끔**: 개발자가 `TOOL_REGISTRY`에 실제 함수를 구현(= 기존 시스템 연결, 목표 6의 "개발자가 연결") → 비개발자는 우 패널 **체크박스**로 켭니다(= 조립). 노드 타입은 여전히 Agent 1종.
- **나중에(Phase 6)** 켭니다. 질문지 도메인은 순수 추출/생성이라 외부 도구가 아직 불필요합니다. 지금은 `data.tools` **통로만** 열어 둡니다.
- **토큰 합산 주의(검증 반영)**: 도구 안에서 *다른 에이전트*를 부르는 경우(agent delegation)에만 `child.run(..., usage=ctx.usage)`로 토큰을 넘겨야 [runlog.py](backend/app/runlog.py) 합산이 안 깨집니다. flatten 서브플로우 경로는 이 함정과 **무관**(각자 독립 노드라 자동 합산).

---

### 4-5. 자동 트리거 / 프로덕션 (목표 4) — ✅ 채택, "트리거는 새 개념 아님"

> **핵심 통찰**: 트리거 종류(수동/웹훅/일정/폼)는 **"누가 `execute`를 시작하나"**일 뿐, 실행 엔진과 무관합니다. 전부 같은 `execute(graph, inputs, emit)` seam을 호출합니다. **그래서 `POST /api/runs/start`가 곧 범용 트리거입니다.**

"고객이 질문지 작성 완료 → 자동 실행"의 정체:

```
[회사 서비스]                    [agent-system]
고객이 폼 작성 완료
   │ POST /api/runs/start { pipeline_id, inputs }   ← inputSchema대로 채워 보냄
   ▼
Run 생성 → execute(graph, inputs, emit) → 결과를 Run.final_result에 저장
   │
   ▼ 회사 서비스가 결과(재질문 목록)를 읽어 고객에게 전달
```

- **MVP**: `RunStartRequest`를 `{pipeline_id, inputs}`로 일반화([runs.py:149](backend/app/runs.py#L149) 한 줄). 외부 서비스가 Input 노드의 `inputSchema`대로 POST하면 끝.
- **프로덕션(Phase 4, [Architecture.md §13](Architecture.md) 연결)** — 같은 seam, **입구만 추가**:
  1. **enqueue 모드**: task를 안 띄우고 `status="pending"` Run만 만들어 즉시 반환(fire-and-forget).
  2. **graph_snapshot 박제**: enqueue 시점의 graph를 `Run.graph_snapshot`에 복사 → 실행 중 누가 파이프라인을 편집해도 **버전 고정**(법무 감사·재현에 필수, Temporal 버저닝 교훈).
  3. **크론 워커**: `python -m app.worker`가 pending을 집어 **같은 `execute()`** 실행 → [runs.py:113-143](backend/app/runs.py#L113-L143)의 마감 로직 재사용.
  4. **인증**: 내부 API 키(에디터/워커 경로 분리).
- **입문자 주의(검증 반영)**: 다중 워커 동시성(`FOR UPDATE SKIP LOCKED`·멱등키)은 **디버깅이 어렵습니다.** **단일 워커**(단순 `UPDATE ... WHERE status='pending'`)로 시작하고, 실제 부하가 확인된 뒤로 미룹니다.
- **durable resume**(중단 후 정확히 그 지점부터 재개)이 정말 필요해지면, 엔진을 안 건드리고 Agent를 `TemporalAgent(agent)`로 감싸는 게 정석입니다(그래프 레이어와 독립). **지금은 불필요.**

---

### 4-6. 비개발자(법무팀) 친화 (목표 6) — ✅ 설계에 반영

| 장치 | 무엇 | 단계 |
| --- | --- | --- |
| **폼 기반 스키마 빌더** | 날 JSON 대신, 필드명·타입·필수를 **클릭으로** 추가 → 내부에서 JSON 스키마로 변환 | Phase 7(프론트) |
| **저장 파이프라인 팔레트** | 만들어 둔 파이프라인을 캔버스에 **끌어다** Subflow로 사용(§4-2) | Phase 3 + 7 |
| **연결 검증** | `isValidConnection`으로 호환되는 포트만 연결되게(실수 방지) | Phase 7 |
| **개발자/비개발자 분담** | 시스템 연결(`TOOL_REGISTRY`, 트리거 배선)은 개발자 / 워크플로우 조립·편집은 비개발자 | 전 단계 |

> ⚠️ **검증이 짚은 현실 점검 하나**: React Flow의 팔레트 드래그는 **HTML Drag-and-Drop**이라 **터치(태블릿) 미지원**입니다. 법무팀이 태블릿을 쓸 가능성이 있으면 처음부터 Pointer Events 대안을 설계해야 합니다 → §9 질문 5.

---

## 5. 노드 6종 최종 (현재 3 + 신규 3, 점진 도입)

> **MVP는 "범용화된 3종"으로 시작**하고, 신규 3종은 **한 번에 하나씩** 추가합니다.

| # | 노드 | 책임 | 단계 |
| --- | --- | --- | --- |
| 1 | **Input** (파이프당 1개) | IO 계약의 SSOT. `inputSchema` 소유, deps로 노출. LLM 없음. **질문지 = `type:paragraph` 인스턴스** | Phase 0 |
| 2 | **Agent** (유일한 LLM 노드, 핵심) | 역할(추출/생성/검토)을 `systemPrompt`+`outputSchema`로 구분. 선택 `tools:[id]`. fan-in 지원 | (기존) |
| 3 | **Output** (파이프당 1개) | 상류 Agent 출력 집계 → `final_result`. EXCLUDED 상류 제외 | (기존) |
| 4 | **Router** (신규) | LLM이 출구(sourceHandle) 선택 → 선택 안 된 가지 EXCLUDED 전파. topo_sort 불변 | Phase 2 |
| 5 | **Subflow** (신규) | `pipelineId` 참조. 실행 전 flatten으로 펼침. UI는 접힌 박스 | Phase 3 |
| 6 | **Loop** (신규) | `bodyPipelineId` + `until` + **`maxIterations`(필수)**. 경계 while. 재질문↔재추출 전용 | Phase 5 |

> **철학**: Tool은 노드가 아니라 *Agent에 붙는 tools*. Trigger도 노드가 아니라 *입구 호출자*. Router/Loop는 *LLM 자유 라우팅*이 아니라 *코드 분기·경계 while*(Pydantic AI가 권장하는 "programmatic hand-off", stable). **노드 타입은 "진짜 새 실행 의미"가 있을 때만 늘립니다.**

---

## 6. 단계별 로드맵 — "한 PR = 한 개념"

> 입문자 제약([CLAUDE.local.md](../CLAUDE.local.md))을 1급으로 존중합니다. 각 단계는 **독립 PR·독립 배포**이며, §3의 5가지 불변식을 깨지 않습니다.

| Phase | 내용 | 크기 | 검증 |
| --- | --- | --- | --- |
| **0** ✅토대 | **deps 범용화만** (NodeDeps→inputs/input_schema, inject_context 일반화, build_deps 단순화, schemas/runs 1줄, SAMPLE_GRAPH·테스트) | ~40줄, **새 노드 0, 새 라이브러리 0** | `test_executor`·`test_api_runs` end-to-end 통과 + `run_cli test` 동일 동작. **여기서 멈춰도 완결된 가치** |
| **1** 입력계약 | `schema_from_fields` + `/runs/start`에서 jsonschema 검증 → 422 | 작음 | 잘못된 타입 입력이 422로 거부 |
| **2** 라우터 | EXCLUDED sentinel + excluded_edges + 핸들 인지 gather + `_run_router` + 루트 예외 술어 | ~40줄 | 한 출구만 실행, 하류 skipped, **Input 안 죽음**(테스트 우선) |
| **3** 서브플로우 | `flatten_graph` 순수함수 + `execute` load_pipeline 인자 + depth/cycle 가드 + `/pipelines/{id}/io` | 중간 | 부모-자식 2단계가 단일 DAG로 펼쳐져 실행, 순환 ValueError |
| **4** 프로덕션 | Run에 `graph_snapshot`/`pending`(**Alembic 1회**) + `app/worker.py`(단일 워커) + 내부 API 키 | 중간 | enqueue된 pending을 워커가 done으로 마감, 편집해도 snapshot 고정 |
| **5** 루프 | Loop 노드 + 경계 while + maxIterations + until 미정의 동작 명시 | 중간 | until 충족/maxIterations 도달로 종료(무한 없음) |
| **6** 도구 | `TOOL_REGISTRY` + build_agent attach + (delegation 시)usage 합산 | 작음 | 도구 호출이 토큰에 집계 |
| **7** 프론트 | 커스텀 노드 6종 + 폼 스키마 빌더 + Subflow 팔레트 DnD + isValidConnection + Router 분기 시각화 | 큼 | 비개발자가 직접 조립·편집 |

> **현재 [TODO.md](TODO.md)와의 관계**: TODO의 "Phase B 에디터"는 위 **Phase 7**에 해당합니다. **Phase 0(deps 범용화)을 에디터보다 먼저** 하면, 에디터를 처음부터 *범용 Input*으로 짓게 되어 나중에 다시 안 고칩니다(프론트가 아직 빈 스캐폴드라 지금이 가장 쌉니다).

---

## 7. 변경 규모 요약 (얼마나 작은지)

| 대상 | MVP(Phase 0) | 전체(Phase 0~6) |
| --- | --- | --- |
| **새 DB 테이블** | 0 | 0 |
| **새 DB 컬럼** | 0 | 2개 (`graph_snapshot`, `pending` 값 — Phase 4에서만, Alembic 1회) |
| **새 라이브러리** | 0 | 0 (durable 필요 시에만 Temporal 검토) |
| **Pipeline/LogEvent 테이블** | 불변 | 불변 (graph JSON이 6종 노드를 그대로 흡수) |
| **execute() 시그니처** | 불변 | `load_pipeline` 선택 인자 1개만 추가 |
| **코드 diff** | ~40줄 | 단계마다 ~40~100줄씩 누적 |

핵심: **데이터 모델은 거의 안 바뀝니다.** `graph`가 JSON이라 새 노드 타입(router/subflow/loop)을 *스키마 변경 없이* 흡수하고, `LogEvent.data`가 JSON이라 새 상태(`skipped`)·접두사 node_id를 그대로 담습니다.

---

## 8. 검토했지만 버린 안 (왜 버렸는지)

| 버린 안 | 이유 |
| --- | --- |
| **`execute()`를 pydantic-graph로 교체** | (a) 데이터 주도 빌더에 **내장 영속성이 없고**(durable resume은 별도 계층), (b) 안정판 BaseNode는 엣지를 *파이썬 타입 주석*에 박아 **입문자 비친화**(공식문서도 명시), (c) sentinel+flatten+경계 while로 현 수요를 충분히 해결. *진짜* 자유 사이클·durable이 검증된 수요가 되면 그때 재검토 |
| **타입드 포트를 1급 개념으로** | "컴파일타임 타입 강제"가 **거짓 약속**. 백엔드 `execute`는 포트 타입을 안 보고(label로만 키잉), 강제는 프론트 `isValidConnection`(UI 가드)에서만 일어남. 6가지 포트 타입을 비개발자가 직접 다루는 건 입문자 제약 위반. → `isValidConnection`은 Phase 7 *UI 편의*로만 채택 |
| **재귀 execute로 서브플로우** | emit 접두사·폴링 node_id 충돌·부모 노드 메트릭 부재를 각각 처리해야 함. **flatten**이 단일 DAG를 만들어 이 모두를 회피(§4-2) |
| **6노드+sentinel+flatten+loop+§13+Alembic+폼빌더를 한 번에** | 입문자 제약과 정면 충돌. **"한 PR = 한 개념"**으로 강제 분리 |
| **다중 워커 동시성을 처음부터** | 디버깅 불가능한 동시성. 단일 워커로 시작, 부하 확인 후 미룸. (단, `graph_snapshot` 박제는 감사 목적이라 단일 워커에서도 채택) |

---

## 9. 당신이 결정해 줘야 할 6가지 (구현 전)

> ✅ **모두 답변됨 — 문서 상단 "결정 확정" 표 참조.** 아래는 각 질문의 원래 맥락입니다.

1. **라우터 분기 방식**: LLM이 출력(예: `Sufficient | NeedsMore`)으로 출구를 고를까요(유연하지만 비용·비결정성), 아니면 `data.routes`에 규칙(필드 비교)을 넣어 코드로 고를까요(단순하지만 표현력 제한)? *재질문 도메인은 LLM형이 자연스러워 보입니다.*
2. **재질문 루프의 `maxIterations` 기본값과 종료 조건(`until`)**: 예) 최대 3회, "추출 충분" 신호 나오면 종료. 비용 안전핀이라 값 확정 필요.
3. **프로덕션 워커**: 단일 프로세스로 충분한가요, 다중 워커가 필요한가요? (단일=단순, 다중=Postgres 전환+복잡도↑)
4. **입력 타입 종류**: MVP는 `text/paragraph/number/boolean/json` 5종 제안. **file 업로드·select(드롭다운)**가 초기에 필요한가요? (처음에 제약을 설계 안 하면 나중 마이그레이션이 고통스럽습니다.)
5. **비개발자 사용 기기**: 데스크톱인가요, 태블릿인가요? 태블릿이면 팔레트 DnD를 Pointer Events 기반으로 처음부터 설계해야 합니다.
6. **Phase 순서**: 라우터(Phase 2) 먼저 vs 서브플로우(Phase 3) 먼저 — 무엇이 더 급한가요? (재질문 분기가 급하면 라우터, 파이프라인 재사용이 급하면 서브플로우)

---

## 부록 A. 세 가지 설계 관점 비교 (적대적 검증 점수)

세 독립 설계를 적대적으로 검증한 점수(1~5, 높을수록 좋음)입니다. **셋 다 "입문자 친화 2점"** → 이 제안서가 *기능*이 아니라 *쪼개는 순서*에 집중하는 이유입니다.

| 평가축 | 최소 진화 | 타입드 포트 | 프로덕션 우선 |
| --- | :---: | :---: | :---: |
| 미니멀리즘 | **4** | 2 | 3 |
| 입문자 친화 | 2 | 2 | 2 |
| 라이브러리 정확성 | **4** | 3 | **4** |
| 현재 코드 재사용 | **5** | 4 | **5** |
| 라우터 실제 동작 | 2 | 3 | 3 |
| 조립 정합성 | 3 | 3 | 3 |
| 프로덕션 경로 | **4** | 3 | **4** |
| 비개발자 사용성 | 3 | 2 | 3 |
| **종합** | **6/10** | 5/10 | **6/10** |

**이 제안서 = 세 안의 최고 아이디어를 합친 것**: 최소 진화의 *deps 범용화·flatten*, 프로덕션 우선의 *NODE_HANDLERS 디스패치·graph_snapshot·prefixed_emit*, 셋 공통의 *EXCLUDED sentinel·Tool은 Agent에 attach·트리거=기존 엔드포인트* + 검증이 잡은 *버그 3종 수정*.

## 부록 B. 근거 자료 (공식문서 확인)

- **Pydantic AI** (v1.106): `StructuredDict`(검증 안 함 → output_validator 필수), agent delegation(`usage=ctx.usage`), output functions, `@agent.tool`+deps, durable execution(Temporal/DBOS), pydantic-graph(BaseNode=타입주석 엣지 / GraphBuilder=데이터 주도이나 내장 영속성 없음).
- **React Flow v12**: `parentId`(시각 그룹, 실행 단위 아님), 다중 `source Handle`(고유 id 필수), `isValidConnection`, `toObject`가 sourceHandle·parentId·data 보존, HTML DnD 터치 미지원.
- **경쟁 제품 패턴**: n8n(Execute Sub-workflow·Merge·Webhook), Dify(Start 8타입·IF/ELSE·Loop), Rivet(control-flow-excluded sentinel·Loop Controller), Langflow(Run Flow·saved component).
