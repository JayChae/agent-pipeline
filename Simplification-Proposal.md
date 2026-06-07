# 단순화 (v3) — 입력·출력 전부 "텍스트"로 + fieldId 제거 ✅ 구현 완료

> **목적**: 비개발자(법무팀)가 쓰기 쉽게. "출력 스키마"·"집중할 입력 칸"·"입력 타입" 같은 개념이 어려워 진입 장벽이 높았다.
> **방식**: 분석 → 제안(장단점) → 사용자가 선택 → 구현 (CLAUDE.local.md). 이 문서는 그 **결정과 구현 결과의 기록**이다.

| 항목 | 내용 |
| --- | --- |
| 문서 상태 | **✅ 구현 완료 (2026-06-07).** [Architecture.md](./Architecture.md) v2 위의 *단순화* 한 라운드 |
| 관련 문서 | [Architecture.md](./Architecture.md)(백엔드 설계) · [Frontend-Design.md](./Frontend-Design.md)(에디터 설계) · [Redesign-Proposal.md](./Redesign-Proposal.md)(v2 근거) |
| 한 줄 요약 | 입력·출력을 **전부 자유 텍스트(string)** 로 통일했다. 출력 스키마·입력 타입·`fieldId`·**입력 칸(양식) 개념 자체**를 제거 → 입력은 **텍스트 박스 1개**, 우 패널은 `label·model·프롬프트`로 줄었다. |

---

## 0. 결과 요약 (TL;DR — 무엇을 결정·구현했나)

| 영역 | 결정 | 구현 결과 |
| --- | --- | --- |
| **출력** | 방안 A — 전부 텍스트 | 모든 Agent 출력 = `str`. `outputSchema`·`StructuredDict`·`output_validator`·`retries` 삭제 |
| **입력** | 텍스트 박스 1개(칸 개념 제거) | 실행 입력 = `{ "input": "자유 텍스트" }` 한 덩어리. `inputSchema`·입력 타입·`required`·`sampleInputs`·`fieldId` 전부 삭제 |
| **컨텍스트 유지** | 현행 유지 | 앞 노드 출력을 다음 프롬프트에 텍스트로 주입(이미 공식 표준 패턴). 새로 한 것 없음 |
| **라우터용 구조화(예외)** | Phase 2로 보류 | "그 노드만" 구조화 출력 재도입(§3-3) — 지금은 안 함 |
| **검증** | — | 백엔드 `pytest` **38개 통과** + CLI end-to-end / 프론트 `tsc -b`+`vite build`+`eslint` 통과. **DB 마이그레이션 없음** |

> **진화 포인트**: 이 문서의 초안(§4)은 입력을 "여러 칸 유지(`required`·한줄/여러줄)"로 추천했으나, 논의 끝에 **"칸 개념을 아예 없애고 큰 텍스트 박스 하나"** 로 더 단순화했다(§4-3). 라벨이 필요하면 사용자가 텍스트 안에 직접 쓴다 — 예: `"사고 일시 → 작년쯤, 상대방 → 김OO"`.

**우 패널 변화**

```
[전] AgentPanel                       [후] AgentPanel
 label / model / systemPrompt          label / model
 userPrompt / outputSchema(JSON)   →    systemPrompt / userPrompt
 retries / fieldId                      (출력스키마·재시도·집중칸 없음)

[전] InputPanel = 칸 추가 빌더         [후] InputPanel = 설명만 (설정 없음)
[전] 실행 폼 = 칸마다 타입별 컨트롤     [후] 실행 폼 = 큰 Textarea 1개
```

---

## 1. 왜 바꿨나 (문제 정의)

목표는 **비개발자가 쉽게 쓰는 것**인데, 세 가지가 너무 어려웠다.

| # | 어려웠던 점 | 사용자 표현 |
| --- | --- | --- |
| 문제1 | **출력 스키마 정의** + "생성/추출/검토"가 뭔지 | *"출력 스키마 정의는 또 뭐고, 생성·추출·검토는 또 뭐고 너무 어려움"* |
| 문제2 | **집중할 입력 칸(`fieldId`)** 이 뭔지 | *"집중할 입력칸은 또 뭔지 이해하기 어려움"* |
| 문제3 | **입력 양식(칸·타입)** 자체가 번거로움 | *"그냥 하나의 큰 텍스트를 하면 되는 거 아니야? 텍스트 안에서 레이블을 주면 되잖아"* |

> **핵심 통찰(사용자)**: *"어차피 AI는 모든 걸 string으로 입력받고 출력한다."* 클로드가 에이전트 워크플로우를 할 때도 서브 에이전트 결과를 **텍스트로 받아** 메인 세션이 평가·요약한다. 인풋/아웃풋 타입을 복잡하게 만들 필요가 없다. 특정 형식(타입)이 필요한 건 **DB 저장·API 호출** 때문인데, 그건 *프롬프트로 구조를 알려주고 Tool을 줘서* 에이전트가 알아서 추출·저장하게 하면 된다.

이 통찰을 **공식문서·현재 코드로 검증**한 뒤, 합의된 방향으로 구현했다.

---

## 2. 핵심 진단 — 복잡성의 "진짜 정체" (당시 코드 기준)

먼저 오해부터 풀었다. 구현 전 코드를 직접 읽고 확인한 사실:

### 2-1. "생성·추출·검토"는 별도 기능이 아니었다
[Architecture.md §4](./Architecture.md)의 "재질문 생성 / 정보 추출 / 충분성 검토"는 **별개의 노드 종류가 아니라**, **같은 Agent 노드 하나**에 프롬프트와 출력 스키마만 다르게 준 *예시 3종*이었다. 없앨 "기능"이 따로 있던 게 아니다 — 애초에 노드는 하나다.

### 2-2. 진짜 복잡성은 "출력 스키마 JSON을 손으로 쓰는 것"이었다
- 백엔드: 우 패널의 `outputSchema`(JSON)가 [agent_factory.py](backend/app/agent_factory.py)에서 `StructuredDict` + `jsonschema` 검증기 + `output_validator` + 실패 시 `ModelRetry`로 변환됐다.
- 프론트: [AgentPanel.tsx](frontend/src/editor/panels/AgentPanel.tsx)의 약 54줄이 이 JSON 입력칸 + 실시간 검증 + 프리셋 버튼에 쓰였다.
- 비개발자에게 `{ "type": "object", "properties": {...} }`를 쓰라는 건 무리 — **이게 문제1의 본체였다.**

### 2-3. `fieldId`·입력 타입은 "DB/API/라우터" 때문에만 필요했다
- `fieldId`는 [agent_factory.py](backend/app/agent_factory.py)의 2줄짜리 순수 UI 편의 기능(graph.py 검증조차 없음)이었다. 모든 입력이 어차피 프롬프트에 주입되므로 **프롬프트 지시 한 줄로 대체** 가능했다.
- 입력 타입(text/number/boolean/json)이 하던 일은 (a) UI 컨트롤 선택 (b) 백엔드 422 검증뿐. **둘 다 값이 DB/API/라우터로 들어갈 때만** 진짜 필요했다(출력 스키마와 같은 논리).

### 2-4. 노드 사이 데이터 전달 (= "컨텍스트 유지"의 정체)
- 하류 노드는 상류 출력을 `gather_upstream_outputs`로 모아 `{라벨: 출력}`로 받고, `inject_context`에서 프롬프트의 `[이전 단계 결과]` 블록에 **텍스트로 주입**했다. **이미 string 친화적**이었다(§5).

---

## 3. 출력(Agent output)을 문자열로 통일 — 방안 A 채택 ✅

### 3-1. 공식문서 검증 결과
- ✅ `output_type=str`은 **pydantic-ai의 기본값**이다. 스키마·검증·재시도 없이 모델의 텍스트 응답을 그대로 반환한다. ([Output 문서](https://pydantic.dev/docs/ai/core-concepts/output/))
- ✅ **이미 절반은 구현돼 있었다.** 빈 스키마면 `output_type=str`로 떨어지는 분기가 있었다.
- ✅ **"Tool로 추출·저장"도 공식 패턴**이다. 출력은 텍스트로 두고, DB/API가 필요한 노드엔 `@agent.tool`(또는 `Tool.from_schema(json_schema)`)을 붙여 에이전트가 직접 저장하게 할 수 있다. ([Tools 문서](https://pydantic.dev/docs/ai/tools-toolsets/tools/))

### 3-2. 정직한 단점 / 주의 (나중 Phase 2·6에서 참고)
| 주의 | 내용 |
| --- | --- |
| **Tool 호출은 '모델의 선택'** | `output_type`으로 구조를 강제하면 "올바른 구조 = 성공 조건"이라 모델이 반드시 맞춘다. 반면 Tool은 모델이 **깜빡하고 안 부를 수도** 있다 → "반드시 구조화된 결과가 필요한 노드"엔 Tool보다 `output_type`이 안전하다. |
| **`Tool.from_schema`는 인자 검증 안 함** | 공식문서 명시: *"validation of the tool arguments will not be performed."* jsonschema 검증 부담이 사라지는 게 아니라 **Tool 안으로 자리만 옮겨간다.** |
| **노드 사이가 텍스트가 됨** | Agent→Agent라면 **오히려 장점**(다음 LLM이 자연어를 그대로 읽음). 딱 한 경우만 예외 ↓ |

### 3-3. 🔑 단 하나의 예외 — 라우터(Phase 2)로 들어가는 값 (보류)
다음 로드맵인 **라우터(조건 분기, [Architecture.md §7](./Architecture.md))** 는 "충분하면 A, 부족하면 B"를 고르려면 **기계가 읽는 값**(예: `is_sufficient: true/false`)이 필요하다. 전부 텍스트면 라우터가 *"응 충분한 것 같아요"* 같은 산문을 다시 파싱해야 해 불안정하다.

> **그래서 구조화 출력이 진짜로 가치 있는 곳은 딱 둘 — ① 라우터로 들어가는 노드, ② DB/API에 저장하는 노드.** 나머지는 텍스트가 맞다. **그 둘은 Phase 2(라우터)·Phase 6(도구)에서 "그 노드에만" 다시 얹는다.** 재도입 비용은 작다(빌드 시점 분기 한 곳).

---

## 4. 입력(Input)을 "텍스트 박스 1개"로 — 칸 개념 제거 ✅

### 4-1. fieldId 삭제
순수 UI 편의 기능이라 삭제했다. "OO만 보고 판단해"라는 **프롬프트 지시로 100% 대체**된다.

### 4-2. 입력 타입 삭제 → 전부 문자열
타입(숫자/예아니오/json)이 하던 422 검증은 "DB/API/라우터" 때만 필요해, 출력과 같은 논리로 제거했다.

### 4-3. (결정) 입력 양식(칸) 개념 자체를 없앴다 — 한 박스로
> 초안은 "여러 칸 + `required` + 한줄/여러줄"을 추천했다. 그러나 사용자가 *"그냥 큰 텍스트 하나, 라벨은 텍스트 안에 직접 쓰면 되잖아"* 라고 제안했고, 검토 결과 **더 단순하고 '모든 건 텍스트' 철학에 더 맞아** 채택했다.

- **Input 노드는 설정이 없다.** 실행할 때 **큰 Textarea 1개**에 자유 텍스트를 적는다.
- 런타임 입력 = `{ "input": "<텍스트>" }` (약속된 키 `input` 하나). `inject_context`가 그 텍스트를 `[입력]`에 그대로 주입.
- 라벨이 필요하면 사용자가 텍스트 안에 직접 쓴다: `"사고 일시 → 작년쯤, 상대방 → 김OO"`.

**감수한 trade-off (의도된 선택)**
- 질문(라벨)이 파이프라인에 따로 저장되지 않는다 → 채우는 사람/외부 시스템이 텍스트 안에 라벨까지 포함한다. (질문지 use case는 회사 시스템이 `"질문 → 답"`으로 합쳐 보내면 됨.)
- 프로덕션 API([§13](./Architecture.md))도 `inputs={"input": "..."}` 한 문자열을 보낸다 — LLM 인터페이스로는 가장 자연스럽다.
- 입력을 **둘로 나눠야 하는** 워크플로우가 정말 생기면 칸 개념을 도로 얹을 수 있다(엔진 seam은 불변).

---

## 5. "컨텍스트 유지" 질문에 대한 답 (현행 유지)

> 사용자 질문: *"에이전트 흐름을 가면서 컨텍스트 유지가 필요한가? 가능한가? pydantic ai에 간편 기능이 있나?"*

- **(간편 기능 있나?) → 있다.** `message_history`(+`result.new_messages()`)로 이전 실행 대화를 다음 실행에 넘긴다.
- **(이 구조에 맞나?) → 아니다.** 공식문서: *"message_history가 있으면 새 system prompt를 만들지 않는다."* ([message-history 문서](https://pydantic.dev/docs/ai/core-concepts/message-history/)) 노드마다 역할(system prompt)이 다른 우리 DAG에선 앞 역할이 새어들고 토큰이 누적된다 → 이 기능은 "같은 역할로 대화 잇기(챗봇)"용.
- **(그럼 우린?) → 이미 올바르게 하고 있다.** "앞 노드 출력을 다음 프롬프트에 텍스트로 주입"이 공식문서의 **programmatic agent hand-off** 패턴 그 자체다([multi-agent 문서](https://pydantic.dev/docs/ai/guides/multi-agent-applications/)).

> **결론**: 컨텍스트 전달은 필요하고 **이미 잘 되고 있다.** 새로 한 것 없음. (오케스트레이터가 런타임에 서브에이전트를 동적으로 호출·평가해야 할 때만 *agent delegation*을 고려 — 고정 그래프엔 해당 없음.)

---

## 6. 실제 변경 범위 (구현 기록)

### 백엔드
| 파일 | 변경 |
| --- | --- |
| [agent_factory.py](backend/app/agent_factory.py) | `NodeDeps`를 `input_text` 한 덩어리로. 출력 항상 `output_type=str`. `outputSchema`·`StructuredDict`·`output_validator`·`fieldId`·`retries` 제거 |
| [graph.py](backend/app/graph.py) | `build_deps(inputs)`가 `inputs["input"]`만 읽음. **`schema_from_fields`·`validate_inputs`·`find_input_node`·입력 타입 표 삭제** |
| [runs.py](backend/app/runs.py) | 입력 검증(422) 단계 제거. 구조 검증(`graph_error`)은 유지 |
| [sample_graph.py](backend/app/sample_graph.py) | Input 노드 빈 data, `SAMPLE_INPUTS={"input": "..."}` |
| [metrics.py](backend/app/metrics.py) | 주석만(attempts는 이제 보통 1) |
| 테스트 | `test_agent_factory`·`test_graph`·`test_executor`·`test_api_runs` 갱신/삭제 → **38개 통과**(스키마·입력검증 테스트 제거) |

> `execute(graph, inputs, emit, …)` 시그니처·API `inputs: dict` 계약은 **그대로**(5가지 불변식 유지).

### 프론트엔드
| 파일 | 변경 |
| --- | --- |
| [AgentPanel.tsx](frontend/src/editor/panels/AgentPanel.tsx) | `outputSchema`·`fieldId`·`retries` 섹션 삭제 → `label·model·프롬프트`만 |
| [InputPanel.tsx](frontend/src/editor/panels/InputPanel.tsx) | 칸 빌더 삭제 → **설명만**(설정 없음) |
| [Playground.tsx](frontend/src/editor/Playground.tsx) | 입력 폼 = **Textarea 1개**, `{ input: 텍스트 }` 전송. `FieldControl`·`coerceInputs` 제거 |
| [InputNode.tsx](frontend/src/editor/nodes/InputNode.tsx) | "입력 칸 N개" → "시작 입력" |
| [EditorPage.tsx](frontend/src/pages/EditorPage.tsx) | `fieldId` 고아 정리 로직 삭제 |
| [types.ts](frontend/src/lib/types.ts)·[constants.ts](frontend/src/lib/constants.ts)·[utils.ts](frontend/src/lib/utils.ts) | `InputField`·`InputType`·`outputSchema`·`fieldId`·`inputSchema`·`sampleInputs`·`INPUT_TYPES`·`OUTPUT_SCHEMA_PRESETS`·`coerceInputs` 삭제 |

> **마이그레이션 없음**: 그래프는 JSON 컬럼이라 노드 모양이 바뀌어도 흡수. 기존 파이프라인에 옛 필드(`outputSchema`/`inputSchema` 등)가 남아 있어도 백엔드가 무시한다.

---

## 7. 미해결/후속 (설계 문서 동기화)

- ⬜ **[Architecture.md](./Architecture.md) §4·§6·§7 / [Frontend-Design.md](./Frontend-Design.md) §5·§8** 은 아직 옛 모델(outputSchema·inputSchema·입력 타입·fieldId)을 설명한다 → 코드와 어긋나므로 동기화 필요(요청 시 진행).
- ⬜ **라우터(Phase 2)** 도입 시 구조화 출력을 "그 노드에만" 재도입(§3-3).

---

## 부록. 공식문서 출처 (검증 완료)
- 출력/`output_type=str`/구조화 출력: https://pydantic.dev/docs/ai/core-concepts/output/
- 함수 도구(`@agent.tool`)·`Tool.from_schema`: https://pydantic.dev/docs/ai/tools-toolsets/tools/ · https://pydantic.dev/docs/ai/tools-toolsets/tools-advanced/
- 메시지 히스토리(컨텍스트 유지): https://pydantic.dev/docs/ai/core-concepts/message-history/
- 멀티 에이전트(programmatic hand-off / agent delegation): https://pydantic.dev/docs/ai/guides/multi-agent-applications/
