# agent-system 설계도 — 백엔드

이 문서는 agent-system 백엔드가 **지금 실제로 어떻게 생겼는지**를 설명하는 설계도다. "무엇을 / 왜 / 어떻게"를 코드 기준으로 적었고, 식별자·상수·파일명은 원문 그대로 백틱으로 감쌌다.

> 형제 문서: [전체](index.md) · [프론트엔드](frontend.md)

백엔드는 한 문장으로 이렇게 일한다. **사용자가 그린 그래프(노드+엣지)를 검사하고, 순서대로 노드를 하나씩 실행하고, 상태 변화를 한 줄씩 기록(이벤트)으로 남기고, 프론트엔드가 그 기록을 ~1초마다 읽어 화면을 갱신한다.**

용어 한 줄 풀이:
- **그래프(graph)**: 노드(상자)와 엣지(상자를 잇는 화살표)로 된 그림. 프론트엔드의 React Flow가 만든 `{nodes, edges, viewport}` JSON.
- **노드(node)**: 그래프의 상자 하나. 종류는 `input`/`agent`/`output` 셋.
- **엣지(edge)**: 노드를 잇는 화살표. `{source, target}` — 출발 노드 → 도착 노드.
- **이벤트(event) / 로그(log)**: "이 노드가 방금 시작했다/끝났다/실패했다" 같은 상태 변화 1건의 기록. DB의 `LogEvent` 한 행이다.
- **emit**: "이벤트 1건을 기록하라"고 부르는 함수. 실행 엔진은 이 함수만 부를 뿐, 어디에 어떻게 저장되는지는 모른다.

---

## 1. 실행 파이프라인 — 시스템의 척추

### 1.1 전체 흐름

그래프 하나가 결과로 바뀌기까지의 길은 항상 같다. 이 길이 시스템의 **척추**다.

```
graph(dict)
   │
   ▼
validate_graph(graph)            ← 구조 검사(개수·라벨·model·tool·끊긴 엣지). 실패하면 ValueError
   │
   ▼
nodes_by_id = {id: node}         ← id로 노드를 빨리 찾으려는 사전(dict)
   │
   ▼
topo_sort(nodes, edges)          ← 화살표 방향을 어기지 않게 노드를 한 줄로 세움(Kahn)
   │
   ▼
build_deps(inputs)               ← 실행 입력 텍스트를 NodeDeps로 포장
   │
   ▼
for node in order:               ← 위상정렬 순서대로 한 개씩
     gather_upstream_outputs(…)  ← 이 노드의 직속 상류(Agent) 출력을 모음
     run_node(…)                 ← 노드 종류별 실행 + 시작/종료 emit
   │
   ▼
outputs[Output 노드 id]          ← Output 노드의 집계 결과 = final_result(반환)
```

이 모든 흐름은 [executor.py](../backend/app/executor.py)의 `execute()` 함수 한 곳에 들어 있고, 그 안에서 쓰는 순수 함수(`validate_graph`·`topo_sort`·`gather_upstream_outputs`·`build_deps`)는 전부 [graph.py](../backend/app/graph.py)에 있다.

> **순수 함수(pure function)**: 입력만 보고 출력을 내며, DB·네트워크·시간 같은 바깥 세계를 건드리지 않는 함수. 그래서 테스트하기 쉽다. `graph.py`는 통째로 순수 함수 모음이다.

### 1.2 `execute()`와 `run_node()`의 시그니처와 책임

```python
async def execute(graph, inputs, emit, model_override=None, timeout=None) -> dict
async def run_node(node, deps, upstream, emit, model_override=None, timeout=None)
```

- **`execute()`의 책임**: 그래프 전체를 끝까지 돌리고 `final_result`(Output 노드의 집계 dict)를 반환한다. 노드 순회·상류 수집·에러 분기를 맡는다.
- **`run_node()`의 책임**: 노드 **한 개**를 종류에 맞게 실행하고, 시작(`running`)과 종료(`done`/`error`) 상태를 `emit`으로 남긴다.

이 두 함수의 **가장 중요한 성질**: `execute()`는 **DB를 모른다.** 상태를 어디에 적을지는 인자로 받은 `emit(node_id, event, data)` 콜백이 정한다. 그래서:
- FastAPI 백그라운드 실행은 `emit`으로 DB에 행을 쓰는 함수([runlog.py](../backend/app/runlog.py)의 `make_emit`)를 넣고,
- CLI 데모([run_cli.py](../backend/app/run_cli.py))는 `emit`으로 콘솔에 `print`하는 함수를 넣는다.

**같은 실행 엔진을 두 군데가 그대로 재사용**한다. 그래서 `executor`가 DB를 import하게 만들면 절대 안 된다.

### 1.3 `emit_state` 래퍼 — 모든 이벤트에 label 주입

`run_node()` 안에는 작은 래퍼가 하나 있다([executor.py](../backend/app/executor.py#L100)):

```python
label = node_label(node)                  # 실행 '그 순간'의 표시 이름

async def emit_state(event, data):
    await emit(nid, event, {"label": label, **data})
```

이 노드가 내보내는 **모든** 이벤트에 `label`(사람이 읽을 표시 이름)을 자동으로 끼워 넣는다. 호출부는 `status`/`output`만 신경 쓰면 되고, label은 한 곳에서 박힌다.

### 1.4 노드 타입별 실행 의미

`run_node()`는 노드 타입으로 분기한다.

| 타입 | LLM 호출 | 반환값 | 의미 |
|------|----------|--------|------|
| `input` | 없음 | `None` | 실행 입력 텍스트를 deps로 기여만 한다. 출력이 `None`이라 상류 수집에서 자동 제외(아래 1.5의 `gather`). |
| `agent` | 있음 | `str` | `build_agent(node["data"])`로 Agent를 만들어 `agent.run()` 1회. 출력은 항상 순수 텍스트. |
| `output` | 없음 | `dict` | 직속 상류 Agent 출력들을 `{label: text}`로 모은 집계 = `final_result`. |

핵심: **Input은 LLM을 부르지 않는다.** 입력은 이미 `deps`에 실려 모든 Agent에게 전달되므로, Input 노드가 따로 출력을 낼 이유가 없다. 그래서 출력이 `None`이고, 상류로 끌려가지 않는다.

`output` 노드의 실행은 한 줄이다([executor.py](../backend/app/executor.py#L110)):

```python
result = dict(upstream)   # 상류 Agent 출력들을 label 키로 모은 집계
```

### 1.5 에이전트 1사이클

Agent 노드가 도는 한 바퀴는 이렇다([executor.py](../backend/app/executor.py#L114)):

```
build_agent(node["data"])                      ← 모델+프롬프트로 Agent 생성
replace(deps, upstream=upstream)               ← 이 노드만의 상류를 실은 deps 사본
user_prompt = data["userPrompt"] or DEFAULT_USER_PROMPT
   │
   ▼
async with asyncio.timeout(timeout):           ← 노드 전체의 벽시계 상한(아래 1.7)
    result = await agent.run(user_prompt, deps=node_deps, model=model_override)
   │
   ▼
compute_metrics(result, model, duration_ms)    ← 토큰·비용·시간·시도 횟수
extract_tool_calls(result)                     ← 어떤 툴이 어떤 인자로 호출돼 무엇을 반환했나
   │
   ▼
emit_state(EVENT_DONE, {status, output, **metrics, [tool_calls]})
```

`DEFAULT_USER_PROMPT`는 "위 맥락(입력·이전 단계 결과)을 바탕으로 지시된 작업을 수행하세요."다. **"무엇을 하라"는 시스템 프롬프트가, 데이터는 deps가** 담으므로 사용자 메시지는 얇은 트리거면 충분하다. 노드가 `userPrompt`를 직접 지정하면 그걸 쓴다.

`tool_calls`는 **비어 있으면 done 페이로드에서 키 자체를 뺀다**([executor.py](../backend/app/executor.py#L134)). 도구를 안 쓴 Agent의 done 모양이 예전과 똑같이 유지되도록(불필요한 키를 안 만든다).

### 1.6 label 스냅샷(node_label) — 실행 시점 이름 박제

`node_label(node)`는 표시 이름을 `data.label > 타입 기본값(NODE_TYPE_LABELS) > id` 순으로 고른다([graph.py](../backend/app/graph.py#L23)).

```python
NODE_TYPE_LABELS = {INPUT: "입력", OUTPUT: "결과"}
```

이 이름은 실행하는 **그 순간**에 골라져 모든 이벤트에 박제된다. 왜 그럴까? 로그는 **과거 기록**이다. 나중에 그래프에서 노드 이름을 바꾸거나, 노드를 지우거나, 파이프라인을 삭제해도, 그 실행의 로그는 자기 이름을 그대로 갖고 있어야 한다. 로그를 "지금"의 그래프로 번역하면 옛 실행을 왜곡하게 된다. 그래서 번역하지 않고 **그때의 이름을 그 자리에 박는다.**

### 1.7 에러·취소·타임아웃 — 실패해도 기록은 남긴다

`execute()`의 노드 순회 루프는 예외를 **두 갈래로** 잡는다([executor.py](../backend/app/executor.py#L60)):

```python
try:
    outputs[node["id"]] = await run_node(...)
except asyncio.CancelledError as e:           # ① 취소(task.cancel)
    e.partial_outputs = outputs
    e.failed_node = node["id"]
    await asyncio.shield(emit(node["id"], EVENT_ERROR, {"status": "error", "label": ...}))
    raise
except Exception as e:                         # ② 그 외 모든 예외(TimeoutError 포함)
    e.partial_outputs = outputs
    e.failed_node = node["id"]
    await asyncio.shield(emit(node["id"], EVENT_ERROR, {"status": "error", "label": ..., "message": str(e) or type(e).__name__}))
    raise
```

두 갈래 모두 공통으로 한다:
1. **부분 결과 보존**: 예외 객체에 `partial_outputs`(여기까지 만든 출력)와 `failed_node`(어디서 멈췄는지)를 붙인다. 호출자(runs.py)가 이걸 꺼내 `final_result`에 남긴다.
2. **error emit을 `asyncio.shield`로 감싼다**: 마감 직전에 취소가 끼어들어도 이 노드의 error 기록 한 줄이 유실되지 않게 한다. (`asyncio.shield`는 감싼 작업이 취소에 휘말리지 않도록 보호하는 장치.)
3. **다시 raise**: 파이프라인을 멈추고, 호출자가 Run을 마감하게 넘긴다.

두 갈래의 차이: 일반 예외는 `message`(실패 사유)를 함께 싣는다. 취소는 사용자 문구를 executor가 정하지 않는다(transport-agnostic — "취소되었습니다" 같은 표현은 호출자 runs.py가 소유).

**타임아웃의 정확한 의미**: `async with asyncio.timeout(timeout)`이 감싸는 것은 "Agent 1회 호출"이 아니라 `agent.run` **전체**다 — 재시도·출력 검증·HTTP 요청까지 모두 포함한 그 노드의 **벽시계(wall-clock) 상한**이다. 초과하면 진행 중인 HTTP 요청까지 끊고 `TimeoutError`를 던진다(→ 위 ② 갈래로 들어가 그 노드가 error). `timeout=None`이면 진짜 무제한(no-op)이라 CLI와 기존 테스트는 시간 제한 없이 돈다.

---

## 2. 노드 모델과 그래프 검증

### 2.1 3종 노드와 개수 규칙

노드는 딱 3종류다.

- **`input` — 정확히 1개**: 실행 입력 텍스트를 공급. LLM 없음.
- **`output` — 정확히 1개**: 상류 Agent 출력을 집계해 `final_result`를 만듦.
- **`agent` — 0개 이상**: 실제 일을 하는 노드. **라벨(label)이 서로 달라야 한다.**

### 2.2 `validate_graph`가 막는 것

[graph.py](../backend/app/graph.py#L49)의 `validate_graph(graph)`는 실행 전 최소 검사를 하고, 위반 시 **사람이 읽을 한국어 `ValueError`**를 던진다.

| 검사 | 막는 것 |
|------|---------|
| 빈 그래프 | 노드가 하나도 없음 |
| Input 개수 | 정확히 1개가 아니면 거부 |
| Output 개수 | 정확히 1개가 아니면 거부 |
| Agent label 중복 | 같은 label이 둘 이상이면 거부 (이유는 2.3) |
| Agent `model` 누락 | `model` 키가 없거나 빈 문자열이면 거부 (없으면 실행 시 `build_agent`가 `KeyError`로 죽음) |
| 미등록 tool id | `data.tools`의 id가 `TOOL_REGISTRY`에 없으면 거부 (없으면 도구가 조용히 빠져 결과가 말없이 달라짐) |
| 끊긴 엣지 | `source`/`target`이 실제 노드가 아니면 거부 (노드 삭제 후 남은 선) |

이 검사들은 **공통점이 있다**: 막지 않으면 나중에 알 수 없는 곳에서 `KeyError`로 죽거나, 결과가 **조용히** 틀어진다. 비개발자가 노드를 조립하므로, 그런 일이 생기기 전에 친절한 메시지로 미리 거부한다.

### 2.3 fan-in 집계와 "라벨 중복 금지"의 이유

`gather_upstream_outputs(node, edges, outputs, nodes_by_id)`는 이 노드의 **직속 상류**(이 노드로 들어오는 엣지의 출발 노드)만 본다([graph.py](../backend/app/graph.py#L151)):

```python
upstream = {}
for e in edges:
    if e["target"] != node["id"]:          # 이 노드로 들어오는 엣지만
        continue
    src = nodes_by_id[e["source"]]
    out = outputs.get(src["id"])
    if src["type"] == AGENT and out is not None:   # Agent 출력만, None 아닐 때만
        upstream[src["data"].get("label")] = out
return upstream                              # {agentLabel: 출력 텍스트}
```

> **fan-in(팬인)**: 여러 노드의 화살표가 한 노드로 모이는 것. 그때 상류가 여럿이 된다.

키가 **label**이라는 게 핵심이다. 두 Agent의 label이 같으면, 두 번째가 첫 번째를 사전에서 **조용히 덮어쓴다** → 한 결과가 통째로 사라진다. 그래서 `validate_graph`가 라벨 중복을 미리 막는 것이다. (Input 출력은 `None`이라 자동 제외 — 입력은 이미 deps로 들어가니 중복으로 끌어올 필요가 없다.)

### 2.4 `topo_sort`(Kahn)와 사이클 금지

`topo_sort`는 화살표 방향을 어기지 않게 노드를 한 줄로 세운다 — Kahn 알고리즘이다([graph.py](../backend/app/graph.py#L121)):

1. 각 노드의 **indegree**(들어오는 화살표 수)를 센다.
2. indegree가 0인 노드(시작점)부터 꺼내며, 꺼낸 노드의 이웃 indegree를 1씩 줄인다.
3. 0이 된 이웃을 큐에 넣는다. 큐가 빌 때까지 반복.

```python
if len(order) != len(nodes):
    raise ValueError("그래프에 사이클이 있어 실행할 수 없습니다 (DAG가 아님)")
```

다 못 꺼내고 남았다 = 서로 물고 도는 고리(사이클)가 있다는 뜻이다. 그래프는 **DAG**(방향성 비순환 그래프)여야만 실행할 수 있다. (참고: `validate_graph`는 사이클을 직접 검사하지 않는다 — `topo_sort`가 실행 직전에 잡는다.)

### 2.5 입력 = 자유 텍스트 한 덩어리

실행 입력은 **약속된 키 하나**(`RUNTIME_INPUT_KEY = "input"`)의 자유 텍스트 한 덩어리다([graph.py](../backend/app/graph.py#L171)):

```python
RUNTIME_INPUT_KEY = "input"

def build_deps(inputs):
    text = inputs.get(RUNTIME_INPUT_KEY)
    return NodeDeps(input_text=text if isinstance(text, str) else "", upstream={})
```

입력 양식(input schema)·타입·필드 ID·입력 검증 같은 건 **없다.** `inputs["input"]`이 없거나 문자열이 아니면 빈 문자열로 안전 처리한다(크래시 방지). 이 `"input"` 키는 프론트엔드 `constants.ts`의 `RUNTIME_INPUT_KEY`와 **양면 계약**이라 값이 일치해야 한다(어긋나면 빈 입력으로 조용히 실행됨).

### 2.6 이중 방어 — 두 번 검증한다

같은 그래프 검증이 **두 곳**에서 일어난다. 일부러다.

1. **HTTP 입구**: `POST /api/runs/start`가 `graph_error(graph)`로 먼저 검사한다. 이건 `validate_graph`를 "오류 문자열 or None" 모양으로 감싼 얇은 어댑터다([graph.py](../backend/app/graph.py#L105)). 실패하면 422로 거부 → 유령 Run이 안 생긴다.
2. **워커 안**: `execute()`가 내부에서 `validate_graph(graph)`를 **다시** 부른다([executor.py](../backend/app/executor.py#L50)).

검증 **규칙**은 `validate_graph` 한 곳에만 있다. `graph_error`는 그 예외를 HTTP에 맞게 변환하는 어댑터일 뿐, 별도 규칙이 아니다. 워커 안의 재검증은 "executor를 다른 경로(CLI 등)로 부를 때도 스스로를 지키게" 하는 자기방어다.

> **의존 방향 주의**: `graph.py`는 `NodeDeps`를 `agent_factory.py`에서 import한다. 즉 `graph.py → agent_factory.py` 방향 의존이 있다. `graph.py`는 여전히 순수·동기지만, 이 한 줄짜리 의존 방향만 알아두면 된다.

---

## 3. 에이전트와 도구

### 3.1 `build_agent(data)` — 노드 설정 → Agent 한 개

[agent_factory.py](../backend/app/agent_factory.py#L28)의 `build_agent`는 노드의 `data` dict 하나를 받아 pydantic-ai `Agent` 하나를 만든다.

```python
agent = Agent(
    model,                                    # data["model"]
    deps_type=NodeDeps,                       # 데이터 통로 타입
    output_type=str,                          # 출력은 항상 순수 텍스트(고정)
    system_prompt=data.get("systemPrompt", ""),  # 역할 = 정적 프롬프트
    tools=selected_tools,                     # 선택된 도구 함수들
    defer_model_check=True,                   # 모델 확인을 실행 시점으로 미룸
)
```

- **`output_type=str`는 하드코딩**이다. 출력 스키마·구조화 출력·`output_validator`·재시도 설정 같은 건 전혀 없다. 모든 Agent 출력은 순수 텍스트다. 역할(추출/생성/검토)은 노드 타입이 아니라 **프롬프트**로만 구분한다.
- **`defer_model_check=True`의 이유**: 모델(프로바이더) 존재 확인을 빌드가 아니라 **실행 시점**으로 미룬다. 그래서 빌드 단계에서 API 키를 요구하지 않아, **키 없이 단위 테스트**(`TestModel` 주입)가 가능하다. 잘못된 모델 문자열은 실제 `run` 때 명확한 에러로 드러난다.

### 3.2 `NodeDeps`와 `@system_prompt` 컨텍스트 주입

`NodeDeps`는 Agent에게 넘길 데이터를 담는 **단 하나의 통로**다([agent_factory.py](../backend/app/agent_factory.py#L15)):

```python
@dataclass
class NodeDeps:
    input_text: str                                  # 시작 입력(자유 텍스트 한 덩어리)
    upstream: dict[str, str] = field(default_factory=dict)  # {nodeLabel: 출력 텍스트}
```

> **이 두 필드가 전부다.** `inputs`·`input_schema` 같은 옛 모양은 없다.

데이터를 프롬프트 문자열에 직접 박지 않는다. 대신 `@agent.system_prompt`로 등록된 `inject_context`가 deps를 읽어 사람이 읽기 좋은 블록으로 렌더한다([agent_factory.py](../backend/app/agent_factory.py#L60)):

```
[입력]
<input_text 또는 (미입력)>

[이전 단계 결과]          ← upstream이 있을 때만
- <label>: <출력 텍스트>
- ...
```

노드별 상류는 `replace(deps, upstream=upstream)`로 deps 사본을 만들어 실어 준다([executor.py](../backend/app/executor.py#L117)) — 원본 deps는 그대로 두고, 노드마다 자기 상류만 다르게 본다. **"역할은 프롬프트, 데이터는 deps"** 라는 분리가 여기서 지켜진다.

### 3.3 model 문자열 규칙

```python
if model.startswith("openai:"):
    raise ValueError("'openai:' 대신 'openai-chat:' 또는 'openai-responses:'를 쓰세요")
```

bare `openai:`는 거부한다(deprecated). 허용되는 건 `openai-chat:`·`openai-responses:`·`anthropic:`처럼 명확한 접두사뿐이다. 이 model 문자열 목록은 프론트엔드 `constants.ts`의 `MODEL_OPTIONS`와 **양면 계약**이다(한쪽만 바꾸면 그 모델이 조용히 안 맞는다).

### 3.4 방어적 도구 배선

`data.tools`(도구 id 목록)를 실제 함수로 바꾸는 과정은 **방어적**이다([agent_factory.py](../backend/app/agent_factory.py#L44)):

```python
raw_tools = data.get("tools")
tool_ids = list(dict.fromkeys(raw_tools)) if isinstance(raw_tools, list) else []
selected_tools = [TOOL_REGISTRY[t] for t in tool_ids if t in TOOL_REGISTRY]
```

- **리스트가 아니면**(`None`·문자열 등 손상된/옛 그래프) → 빈 도구로 본다(크래시 방지).
- **`dict.fromkeys`로 중복 id 제거** → 같은 도구 2번 등록은 pydantic-ai가 에러로 거부하므로 미리 한 번만 남긴다.
- **미등록 id는 조용히 skip** → 그래프 단계의 `validate_graph`가 이미 미리 막으므로 여기선 단순히 건너뛴다.

### 3.5 `TOOL_REGISTRY` — 데모 도구

[tools.py](../backend/app/tools.py)에는 도구 id → 함수 매핑이 있다.

```python
TOOL_REGISTRY = {
    "download_file": download_file,
    "register_followup": register_followup,
}
```

두 도구 모두 **평문 함수**다(데모용 깡통 구현). pydantic-ai 규칙대로, `RunContext`가 필요 없는 평범한 함수는 타입 힌트 + docstring만 있으면 도구가 된다 — **docstring의 인자 설명이 LLM에게 보여줄 도구 스키마**가 된다. 둘 다 `DEMO_DELAY_SECONDS`(기본 2.0초)만큼 `asyncio.sleep` 한 뒤 성공 문자열을 돌려준다(실제 도구처럼 '일하는 척'). `asyncio.sleep`을 쓰는 이유: 이벤트 루프를 막지 않아 동시에 도는 다른 실행을 안 얼린다. 이 도구 id들은 프론트엔드 `constants.ts`의 `TOOL_OPTIONS` id와 **양면 계약**이다.

### 3.6 `metrics.py` — 순수·DB-free

[metrics.py](../backend/app/metrics.py)는 Agent 실행 결과에서 요약지표와 도구 호출을 뽑는 순수 함수 모음이다. **왜 따로 떼어 뒀나?** DB-free인 executor 경로가 DB 코드에 닿지 않게 하려고. `metrics.py`는 DB를 import하지 않는다.

**`compute_metrics(result, model_str, duration_ms)`** → `{tokens, cost, duration_ms, attempts}`:
```python
usage = result.usage                      # 속성(괄호 없음). total_tokens = input+output
provider, ref = _split_model(model_str)
try:
    cost = float(calc_price(usage, ref, provider_id=provider).total_price)
except Exception:
    cost = 0.0                            # 가격표에 없거나 오프라인 → 안전 폴백
```

- **`_count_attempts(result)`**: 메시지 기록에서 `RetryPromptPart`(모델 재시도) 수를 세어 **+1**(총 시도 횟수). 출력이 텍스트라 보통 1이다.
- **`_split_model`**: model 문자열을 `(provider, model_ref)`로 분리. `openai-chat`/`openai-responses` 접두사는 가격표상 provider `"openai"`로 매핑한다.

**`extract_tool_calls(result)`** → `[{name, args, result}]`:
1. 먼저 `BaseToolReturnPart`들을 훑어 `tool_call_id → 반환 문자열` 맵을 만든다.
2. `BaseToolCallPart`들을 **메시지·파트 순서대로** 훑어 `{name, args(dict), result}` 리스트를 만든다(순서 보존, 멀티스텝도 그대로 이어짐).
3. 짝 없는 호출(반환 누락)은 `result=None`.

`Base*` 부모 클래스로 매칭하는 이유: 평범한 함수 툴뿐 아니라 다른 종류의 툴 파트까지 한꺼번에 잡기 위해서다. `RetryPromptPart`는 `BaseToolReturnPart`의 서브클래스가 아니라 끌려오지 않는다(확인됨). 비어 있으면 executor가 done 페이로드에서 `tool_calls` 키 자체를 뺀다(1.5 참고).

---

## 4. 데이터 모델과 저장소

### 4.1 3개의 테이블

저장은 SQLite 파일(`dev.db`) 하나, 테이블 3개다([models.py](../backend/app/models.py)).

**`Pipeline`** — 저장된 워크플로우(그래프):

| 필드 | 타입 | 의미 |
|------|------|------|
| `id` | int (PK) | 기본 키 |
| `name` | str | 이름 |
| `description` | str \| None | 설명 |
| `graph` | dict (JSON) | `{nodes, edges, viewport}`. **DB에서 NULLABLE** |
| `created_at` / `updated_at` | datetime | 생성·수정 시각 |
| `deleted_at` | datetime \| None | **soft delete 마커**: NULL이면 활성, 값이 있으면 삭제됨 |

**`Run`** — 1회 실행:

| 필드 | 타입 | 의미 |
|------|------|------|
| `id` | int (PK) | 기본 키 |
| `pipeline_id` | int (FK, index) | 어느 파이프라인을 실행했나 |
| `status` | str | `running` / `done` / `error` (기본 `running`) |
| `inputs` | dict (JSON) | 이 실행의 입력(`{"input": "..."}`) |
| `final_result` | dict \| None (JSON) | Output 집계 또는 부분 결과 |
| `error` | str \| None | 실패 사유 메시지 |
| `total_tokens` | int | 누적 토큰(기본 0) |
| `total_cost` | float | 누적 비용(기본 0.0) |
| `created_at` / `finished_at` | datetime | 시작·종료 시각 |

**`LogEvent`** — 실행 이벤트 1건 = 1행(append-only):

| 필드 | 타입 | 의미 |
|------|------|------|
| `id` | int (PK) | 기본 키 |
| `run_id` | int (FK) | 어느 실행의 이벤트인가 |
| `seq` | int | run 안에서 1씩 증가하는 순번(재생 정렬용) |
| `node_id` | str | 어느 노드의 이벤트인가 |
| `event` | str | `node_status` / `done` / `error` |
| `data` | dict (JSON) | 상태·출력·지표·label 등 페이로드 |
| `created_at` | datetime | 기록 시각 |

### 4.2 LogEvent = 이벤트 로그, 가변 상태 테이블 없음

핵심 설계: **"노드가 지금 어떤 상태인가"를 따로 저장하는 가변 테이블이 없다.** 대신 `LogEvent`(추가만 되는 이벤트 로그)를 `seq` 순으로 **재생(replay)**해서 노드 상태를 재구성한다. 같은 `node_id`의 이벤트가 여럿이면 **나중 `seq`가 앞을 덮어쓴다** → 그게 그 노드의 최신 상태다(자세한 재구성은 §6).

> 이벤트는 **딱 3종류**다: `node_status`(running으로 시작), `done`(Agent 완료 + 지표), `error`(실패). `EVENT_TOOL` 같은 건 없다. (코드 주석에 `tool` 같은 단어가 보일 수 있으나 그런 이벤트 타입은 정의되어 있지 않다.)

### 4.3 복합 인덱스로 증분 폴링

```python
__table_args__ = (Index("ix_logevent_run_seq", "run_id", "seq"),)
```

`(run_id, seq)` 복합 인덱스가 핵심이다. 폴링은 항상 "한 run의 이벤트를 `seq > since` 조건으로" 읽으므로, 이 인덱스 하나로 증분 조회를 인덱스만으로 처리한다(`run_id` 단독 조회도 이 인덱스가 커버해서 `run_id`엔 별도 인덱스를 안 단다).

### 4.4 JSON 컬럼 주의 — 새 dict를 재할당하라

`graph`·`inputs`·`final_result`·`LogEvent.data`는 JSON 컬럼이다. SQLAlchemy는 dict **내부**를 제자리에서 고친 변경을 못 알아챈다. 그래서 값을 바꿀 땐 **새 dict를 통째로 재할당한 뒤 commit**해야 한다. (예: `update_pipeline`이 `setattr(p, "graph", value)`로 새 값을 재할당하는 것 — 제자리 수정이 아님.)

### 4.5 `db.py` — 고정 경로와 연결 설정

[db.py](../backend/app/db.py)는 저장소 배선을 맡는다.

```python
DB_PATH = Path(__file__).resolve().parent.parent / "dev.db"   # CWD와 무관하게 같은 DB
```

`dev.db` 경로를 이 파일 기준 절대경로로 고정한다 → 어디서 uvicorn을 켜든 **같은 DB**를 본다.

- **연결별 PRAGMA**: `make_engine`이 연결마다 `busy_timeout=5000`(잠겨 있으면 5초 대기)과 `foreign_keys=ON`(SQLite는 FK가 기본 OFF)을 건다. 이건 연결마다 다시 켜야 하므로 connect 리스너로 처리한다.
- **WAL은 부팅 시 1회**: WAL(Write-Ahead Logging)은 DB 파일에 박히는 영속 설정이라 `init_db`에서 한 번만 켠다. 그리고 `create_all`로 **없는 테이블만 생성**한다(이미 있는 테이블의 컬럼을 바꾸는 마이그레이션 도구는 없다).
- **`get_session()`**: `Depends`용 제너레이터가 정의되어 있으나, **현재 라우트는 쓰지 않는다.** `runs.py`/`pipelines.py`는 모두 `with Session(engine)`을 직접 연다(짧은 세션 패턴).

### 4.6 `utc_now()`가 naive UTC인 이유

```python
def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)
```

SQLite는 타임존(tzinfo)을 저장하지 못해, 읽으면 naive(tz 없는)로 돌아온다. tz가 섞이면 시각을 비교할 때 `TypeError`가 난다 → 처음부터 tzinfo 없는 UTC로 통일해 그 충돌을 막는다. 이건 **단일 프로세스 MVP**라 가능한 단순함이다.

---

## 5. API와 런 수명주기

실행 API는 전부 [runs.py](../backend/app/runs.py)에 있다. 핵심은 "executor를 FastAPI 백그라운드 task로 감싸고, 폴링·취소·타임아웃을 붙인다"이다.

### 5.1 `POST /api/runs/start` — TOCTOU-safe 준비

`start_run`은 즉시 `{run_id}`만 돌려주고, 실제 실행은 백그라운드로 넘긴다. 준비는 `_prepare_run`이 **한 트랜잭션**에서 한다([runs.py](../backend/app/runs.py#L75)):

```python
with Session(engine) as s:                      # 한 세션 = 한 트랜잭션
    pipeline = s.get(Pipeline, pipeline_id)
    if pipeline is None or pipeline.deleted_at is not None:
        raise HTTPException(404, "pipeline을 찾을 수 없습니다.")
    graph = pipeline.graph or {"nodes": [], "edges": []}   # NULL graph → 빈 그래프 취급
    struct_error = graph_error(graph)
    if struct_error is not None:
        raise HTTPException(422, struct_error)   # 구조 위반 → Run 만들기 전 거부
    run = Run(pipeline_id=pipeline_id, inputs=inputs)
    s.add(run); s.commit(); s.refresh(run)
    return run.id, graph
```

- **조회+검증+생성을 한 트랜잭션에 묶는 이유(TOCTOU 방지)**: 조회와 생성 사이에 파이프라인이 지워지는 빈틈을 없앤다. (TOCTOU = Time-Of-Check to Time-Of-Use, "검사한 뒤 쓰는 사이"에 상태가 바뀌는 틈.)
- **NULL graph는 404가 아니라 422**: graph 컬럼이 NULL이어도 빈 그래프로 두어, `validate_graph`가 "그래프가 비어 있습니다"로 명확히 422 거부한다(존재하는 파이프라인을 404로 오인하지 않게).
- **유령 Run 방지**: 구조가 잘못된 그래프는 Run을 만들기 **전에** 422로 막아 DB에 쓰레기 Run이 안 남는다.

준비 후 백그라운드 task를 만들고 **강한 참조**를 남긴다([runs.py](../backend/app/runs.py#L185)):

```python
task = asyncio.create_task(_run_in_background(run_id, graph, inputs))
_tasks[run_id] = task                            # GC 방지 + cancel이 찾을 수 있게
task.add_done_callback(_cleanup)
```

`_tasks`(모듈 레벨 dict)에 담는 이유 두 가지: ① 가비지 컬렉터가 실행 중인 task를 회수하지 못하게, ② `cancel`이 `run_id`로 task를 찾을 수 있게.

### 5.2 백그라운드 작업 — 단 한 번의 마감

`_run_in_background`가 마감(성공/실패/취소)을 **혼자** 책임진다([runs.py](../backend/app/runs.py#L136)). executor는 예외만 올려보낸다. 핵심 구조: **각 분기는 `(status, error, final_result)`만 정하고, 실제 쓰기는 맨 끝에서 `asyncio.shield`로 단 한 번** 한다.

```python
try:
    result = await execute(graph, inputs, emit, model_override=_MODEL_OVERRIDE, timeout=RUN_TIMEOUT_SECONDS)
except asyncio.CancelledError as e:
    cancelled = True
    status, error, final_result = STATUS_ERROR, "실행이 취소되었습니다.", _partial(e)
except TimeoutError as e:
    status, error, final_result = STATUS_ERROR, f"실행이 제한 시간({RUN_TIMEOUT_SECONDS}초)을 초과했습니다.", _partial(e)
except Exception as e:
    status, error, final_result = STATUS_ERROR, str(e), _partial(e)
else:
    status, error, final_result = STATUS_DONE, None, result

await asyncio.shield(_finish(run_id, status, error=error, final_result=final_result))
if cancelled:
    raise asyncio.CancelledError
```

**중요: `cancelled` 런 상태는 없다.** 취소·타임아웃·예외 **전부 `error`로 종결**되고, 셋은 **메시지로만** 구분된다("실행이 취소되었습니다." / "제한 시간(...)을 초과했습니다." / 원래 예외 메시지). 그리고 어느 경로든 `_partial(e)`로 `partial_outputs`(부분 결과)와 `failed_node`를 꺼내 `final_result`에 보존한다.

`asyncio.shield`로 마감을 감싸는 이유: 마감 도중 취소가 끼어들어도 Run이 `running`에 영구히 남지 않게.

### 5.3 비용 안전핀 — 타임아웃

```python
RUN_TIMEOUT_SECONDS = _env_timeout()
```

`.env`의 `RUN_TIMEOUT_SECONDS`를 초로 읽는다(기본 120). `_env_timeout`은 **견고하다**([runs.py](../backend/app/runs.py#L47)): `'0'`·`'-5'`·`'abc'`·빈 값·미설정은 전부 기본 120으로 폴백한다(`float(... or 120)`은 `'0'`·`'abc'`를 못 거르므로 try/except + `value > 0` 검사로 처리). 이 값이 §1.7의 `timeout`으로 들어가 노드 벽시계 상한이 된다.

### 5.4 `POST /api/runs/{id}/cancel` — 멱등

```python
task = _tasks.get(run_id)
if task is None or task.done():
    return {"cancelled": False}
return {"cancelled": task.cancel()}
```

모르는 id이거나 이미 끝난 run이면 `{"cancelled": False}`. 실행 중이면 `task.cancel()` 결과를 돌려준다. **멱등**(idempotent)이다 — 두 번 눌러도 안전하다.

### 5.5 `GET /api/runs` 목록

`list_runs`는 실행 이력 요약 목록(최신순)을 돌려준다([runs.py](../backend/app/runs.py#L191)). `RunSummary`로 Pipeline을 **join**해 `pipeline_name`을 함께 싣는다.

- **soft-deleted 파이프라인의 실행도 포함**한다(이력 보존). Run의 FK가 살아 있어 join이 성립한다. (`list_pipelines`는 deleted를 빼지만, `list_runs`는 일부러 안 뺀다 — 의도적 비대칭.)
- **라우트 등록 순서 주의**: `""`(목록)를 `/{run_id}`(단건)보다 **먼저** 선언한다. FastAPI는 등록 순서로 매칭하므로, `/api/runs`가 `/{run_id}`로 잘못 잡히지 않게.

### 5.6 부팅 시 고아 런 청소

[main.py](../backend/app/main.py)의 `_reap_orphan_runs`는 서버가 켜질 때(lifespan) 도는데, 아직 `running`인 Run을 찾아 `error`로 마감한다. MVP는 단일 프로세스라, **부팅 시점에 `running`인 Run은 무조건 지난 서버가 도중에 죽어 남은 유령**이다 → "서버 재시작으로 실행이 중단되었습니다."로 정리한다. (이 작업은 DB가 잠겨 있으면 멈출 수 있어 별도 스레드로 오프로드한다.)

### 5.7 파이프라인 CRUD

[pipelines.py](../backend/app/pipelines.py)는 `/api/pipelines` CRUD다. 핸들러는 전부 `sync def + with Session(engine)`(FastAPI가 sync 핸들러를 threadpool에서 돌림).

- **저장은 검증하지 않는다** — 미완성 초안 저장을 허용한다. 잘못된 그래프는 `/runs/start`의 `graph_error` 게이트가 실행 시점에 막는다.
- **soft delete** — `delete`는 행을 지우지 않고 `deleted_at`만 찍는다(Run의 FK 보존). 읽기 경로(`_get_active`)는 deleted를 404로 취급한다.
- **`update`는 부분 수정** — `model_dump(exclude_unset=True)`로 "안 보낸 필드"와 "보낸 null"을 구분한다. 실제로 값이 바뀐 게 있을 때(`dirty`)만 `updated_at`을 갱신한다(빈/무변경 PUT이 목록의 '최근 수정순'을 안 흔들게).
- **`PipelineResponse.graph`는 Optional** — DB의 graph가 NULL인 행도 500 없이 조회되게 `None`을 허용한다.

---

## 6. 서버 측 폴링과 상태 재구성

프론트엔드는 SSE가 아니라 **폴링**으로 진행 상황을 본다(~1초마다). 서버는 그때마다 "바뀐 노드만"을 골라 돌려준다.

### 6.1 `GET /api/runs/{id}?since=cursor` — 증분 델타

```python
logs = s.exec(
    select(LogEvent)
    .where(LogEvent.run_id == run_id, LogEvent.seq > since)
    .order_by(LogEvent.seq)
).all()
...
cursor = logs[-1].seq if logs else since
```

- `since`보다 **큰 `seq` 이벤트만** 읽는다(이번 틱에 새로 바뀐 노드만). 응답의 `cursor`(받은 이벤트 중 가장 큰 seq)를 클라이언트가 다음 `since`로 그대로 넘긴다.
- `since` 기본값은 `-1`이다. **`since=-1`(최초 폴링)** = 모든 이벤트 = 전체 노드, 그리고 `inputs`도 함께 싣는다. **`since≥0`(증분 틱)** = `inputs`를 생략한다(`inputs=run.inputs if since < 0 else {}`) — 실행 내내 안 바뀌는 입력 블롭을 매 틱 재전송하지 않으려고.

### 6.2 read-time 재구성

§4.2에서 말한 "이벤트 재생"이 여기서 일어난다([runs.py](../backend/app/runs.py#L237)):

```python
nodes = {
    lg.node_id: NodeState(**{"status": _EVENT_STATUS.get(lg.event, STATUS_RUNNING), **lg.data})
    for lg in logs
}
```

`seq` 오름차순이라 같은 `node_id`는 **뒤 이벤트가 앞을 덮어써** 최신 상태만 남는다. status는 **`data`의 status를 우선**으로 쓰되, 그게 없으면 이벤트 타입으로 보정한다(`_EVENT_STATUS`: done→`done`, error→`error`, node_status→`running`). 이 보정 덕분에 status가 없는 구버전·비정상 행을 만나도 폴링이 500나지 않는다.

### 6.3 `runlog.make_emit` — 1 emit = 1 LogEvent 행

[runlog.py](../backend/app/runlog.py)의 `make_emit(run_id)`는 §1에서 말한 `emit` 콜백의 DB 버전이다.

```python
seq = itertools.count()                     # run 안에서 1씩 증가(in-process 카운터)

async def emit(node_id, event, data):
    n = next(seq)
    def _write():
        with Session(engine) as s:          # 쓸 때만 잠깐 여는 짧은 세션
            s.add(LogEvent(run_id=run_id, seq=n, node_id=node_id, event=event, data=data))
            if event == EVENT_DONE:         # done 행에만 토큰·비용이 있다 → run 합계 누적
                run = s.get(Run, run_id)
                if run is not None:
                    run.total_tokens += data.get("tokens", 0)
                    run.total_cost += data.get("cost", 0.0)
                    s.add(run)
            s.commit()
    await anyio.to_thread.run_sync(_write)  # 동기 DB 작업을 스레드로 오프로드
```

- **1 emit = 1 행**, 그것도 **짧은 세션**으로(SQLite 락 회피).
- `seq`는 **in-process 카운터**로 충분하다 — run 1개 = 백그라운드 task 1개라 `emit`이 순차로만 불린다(`execute`가 `await`으로 하나씩).
- **`done` 이벤트에서만** `Run.total_tokens`/`total_cost`를 누적한다(토큰·비용은 done 행에만 있으므로).

### 6.4 `NodeState` `extra="ignore"` 계약

`NodeState`([schemas.py](../backend/app/schemas.py#L34))는 폴링 응답에서 노드 하나의 최신 상태다. `LogEvent.data`를 그대로 펼친 모양이라, done 행에만 채워지는 필드(`output`·`tokens`·`cost`·`duration_ms`·`attempts`·`message`·`tool_calls`)는 전부 선택값이다.

**중요한 계약**: pydantic 기본값(`extra="ignore"`)이라, **여기 선언되지 않은 `LogEvent.data` 키는 응답에서 조용히 사라진다.** 그러니 emit에 새 필드를 추가하면 `NodeState`에도 같은 필드를 **반드시** 추가해야 한다(안 하면 프론트엔드에 안 보인다 — 실패가 조용하다). `tool_calls`가 이 규칙대로 추가된 예다.

### 6.5 이벤트·상태 상수표

오타로 조용히 안 맞는 일을 막으려고 [models.py](../backend/app/models.py)에서 한곳에 정의한다.

| 상수 | 값 | 의미 |
|------|-----|------|
| `EVENT_NODE_STATUS` | `"node_status"` | 노드 상태 변화(running) 기록 |
| `EVENT_DONE` | `"done"` | Agent 실행 완료 + 요약지표 |
| `EVENT_ERROR` | `"error"` | 노드 실행 중 예외 |
| `STATUS_RUNNING` | `"running"` | 노드/Run이 진행 중 |
| `STATUS_DONE` | `"done"` | 완료 |
| `STATUS_ERROR` | `"error"` | 실패 |

`event`(기록의 종류)와 `status`(노드의 상태)는 글자가 겹치기도 하지만 의미가 다르다: `event`는 "무슨 종류의 기록인가", `status`는 `data` 안의 "노드가 지금 어떤 상태인가"다.

---

## 7. 테스트와 개발 도구

### 7.1 키 없는 테스트 — TestModel 주입 3계층

모든 테스트는 **API 키 없이** 돈다. 실제 모델 대신 `TestModel`(더미)을 끼우는데, executor가 agent를 내부 생성하느냐 아니냐에 따라 주입 지점이 3계층이다.

1. **`agent.override(model=TestModel())`** — agent 인스턴스를 직접 들고 있을 때([test_agent_factory.py](../backend/tests/test_agent_factory.py)). `build_agent`가 만든 agent를 그 자리에서 갈아끼운다.
2. **`execute(..., model_override=TestModel())`** — executor가 agent를 내부 생성하므로 인스턴스 override가 불가능 → `execute`의 인자로 모델을 주입([test_executor.py](../backend/tests/test_executor.py)). 공식 검증된 `agent.run(model=...)` 경로.
3. **`monkeypatch.setattr("app.runs._MODEL_OVERRIDE", TestModel())`** — HTTP를 통해 백그라운드 실행을 테스트할 때([test_api_runs.py](../backend/tests/test_api_runs.py)). 모듈 레벨 seam을 패치한다.

**취소·타임아웃 테스트**는 `TestModel` 대신 일부러 오래 자는 `FunctionModel`(`asyncio.sleep`)을 주입한다. `cancel`은 노드가 sleep에 들어간 걸 폴링으로 확인한 뒤 취소하고, `timeout`은 `RUN_TIMEOUT_SECONDS`를 0.2초로 줄여 초과를 유도한다. 둘 다 결과가 `status=error`로 끝나는지, `failed_node`가 보존되는지 검증한다.

### 7.2 conftest — 단 하나의 autouse 픽스처

[conftest.py](../backend/tests/conftest.py)에는 픽스처가 딱 하나다.

```python
@pytest.fixture(autouse=True)
def _no_tool_delay(monkeypatch):
    monkeypatch.setattr(app.tools, "DEMO_DELAY_SECONDS", 0)
```

데모 도구의 2초 sleep을 0으로 만들어, 도구를 켠 테스트가 sleep 때문에 느려지지 않게 한다. `autouse=True`라 모든 테스트에 자동 적용된다.

### 7.3 API·runlog 테스트는 temp-FILE SQLite

API와 runlog 테스트는 인메모리 SQLite가 아니라 **임시 파일 DB**를 쓴다(`tmp_path / 'test.db'`). 이유: 백그라운드 task가 **다른 스레드에서 새 연결**을 여는데, 인메모리 sqlite는 연결마다 별도 DB라 빈 DB를 보게 된다. 파일 DB라야 같은 데이터를 공유한다. 격리를 위해 engine을 import해 둔 모든 모듈(`app.db`·`app.main`·`app.runlog`·`app.runs`·`app.pipelines`)에서 한꺼번에 갈아끼운다.

### 7.4 SAMPLE_GRAPH는 app/에

[sample_graph.py](../backend/app/sample_graph.py)는 가장 작은 end-to-end 그래프(Input → Agent(재질문생성) → Output)와 `SAMPLE_INPUTS`를 정의한다. 이게 **`app/` 안에** 있는 이유: `run_cli`와 여러 테스트가 함께 쓰는데, **앱(app)은 테스트를 import하지 않아야** 하기 때문이다(테스트가 app을 import할 뿐). 그래서 공유 자원을 app 쪽에 둔다.

[run_cli.py](../backend/app/run_cli.py)는 이 그래프를 **콘솔 emit**으로 돌려 seam 순수성을 시연한다 — `emit`이 `print`라 DB 없이도 executor가 그대로 동작함을 눈으로 보여준다. `python -m app.run_cli test`는 키와 무관하게 `TestModel`로 강제하고, 인자 없이 실행하면 `OPENAI_API_KEY`가 있을 때만 실제 모델을 쓴다.

### 7.5 의존성 핀과 실행 명령

[pyproject.toml](../backend/pyproject.toml)은 "직접 쓰면 직접 선언" 원칙을 지킨다 — `genai-prices`(metrics.py의 비용 계산)·`anyio`(스레드 오프로드)처럼 상위 라이브러리에 묻어 따라오던 것도 직접 import하면 명시 선언한다(상위가 빼면 import 단계에서 깨지는 걸 방지). 테스트 의존성(`pytest`·`httpx`)은 `[dev]` extra에 둔다.

자주 쓰는 명령:

```bash
pip install -e ".[dev]"          # 의존성 + 테스트 도구 설치
uvicorn app.main:app --reload    # 서버 실행 (http://localhost:8000/docs)
pytest                           # 전체 테스트 (API 키 불필요)
python -m app.run_cli test       # 키 없이 end-to-end 데모 (콘솔 emit)
```
