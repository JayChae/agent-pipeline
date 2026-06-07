"""실행 엔진 — 그래프를 위상정렬 순서대로 노드 1개씩 실행하는 단일 seam(§7).

설계 근거: Architecture.md §7(execute pseudocode + run_node 분기).
execute는 **DB를 모른다** — 상태 기록은 인자로 받은 `emit`만 한다(runlog.make_emit).
그래서 A4(FastAPI 백그라운드 task)·§13(워커)이 이 함수를 그대로 재사용한다.
"""

import asyncio
from dataclasses import replace
from time import perf_counter

from app.agent_factory import build_agent
from app.graph import (
    AGENT,
    INPUT,
    OUTPUT,
    build_deps,
    find_output_node,
    gather_upstream_outputs,
    node_label,
    topo_sort,
    validate_graph,
)
from app.metrics import compute_metrics, extract_tool_calls
from app.models import (
    EVENT_DONE,
    EVENT_ERROR,
    EVENT_NODE_STATUS,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_RUNNING,
)

# Agent에 넘기는 사용자 메시지의 기본값. "무엇을 하라"는 systemPrompt가, 데이터는 deps가
# 담으므로 사용자 메시지는 얇은 트리거면 충분(§7). 노드가 userPrompt를 지정하면 그걸 쓴다.
DEFAULT_USER_PROMPT = "위 맥락(입력·이전 단계 결과)을 바탕으로 지시된 작업을 수행하세요."


async def execute(graph: dict, inputs: dict, emit, model_override=None, timeout: float | None = None) -> dict:
    """그래프를 끝까지 실행하고 Output 노드의 집계 결과(final_result)를 반환(§7).

    인자:
        graph: {"nodes": [...], "edges": [...]} (React Flow toObject())
        inputs: {"input": "<자유 텍스트>"} — 실행 시 입력(단순화 v3, 약속된 키 하나)
        emit: async (node_id, event, data) — 상태/결과를 기록(보통 runlog.make_emit)
        model_override: 테스트/CLI에서 TestModel 등을 주입(기본 None=노드 자기 모델 사용)
        timeout: Agent 1회 호출의 제한 시간(초). None이면 무제한(CLI·기존 테스트). A4가 비용
            안전핀으로 주입 — 초과 시 TimeoutError가 나 아래 except로 들어가 그 노드를 error 처리.
    """
    validate_graph(graph)
    nodes_by_id = {n["id"]: n for n in graph["nodes"]}
    order = topo_sort(graph["nodes"], graph["edges"])
    deps = build_deps(inputs)

    outputs: dict = {}
    for node in order:
        upstream = gather_upstream_outputs(node, graph["edges"], outputs, nodes_by_id)
        try:
            outputs[node["id"]] = await run_node(node, deps, upstream, emit, model_override, timeout)
        except asyncio.CancelledError as e:
            # 취소(task.cancel)도 이 노드를 error로 남긴다 — 안 그러면 폴링에서 이 노드가
            # 'running'으로 영구히 남는다. 부분 결과도 실패와 똑같이 보존한다.
            # (사용자 문구는 transport-agnostic한 executor가 아니라 호출자(runs.py)가 소유.)
            e.partial_outputs = outputs
            e.failed_node = node["id"]
            await asyncio.shield(
                emit(node["id"], EVENT_ERROR, {"status": STATUS_ERROR, "label": node_label(node)})
            )
            raise
        except Exception as e:
            # 중간 노드 실패 → 지금까지의 출력을 보존하고(부분 결과) 어디서 멈췄는지 남긴다.
            e.partial_outputs = outputs
            e.failed_node = node["id"]
            # status를 함께 실어 done과 모양을 통일. 메시지가 비면(TimeoutError 등) 타입명으로 폴백.
            # emit도 shield — 마감 직전 취소가 끼어도 이 노드의 error 행이 유실되지 않게.
            await asyncio.shield(
                emit(node["id"], EVENT_ERROR, {
                    "status": STATUS_ERROR,
                    "label": node_label(node),
                    "message": str(e) or type(e).__name__,
                })
            )
            raise  # 파이프라인 중단 — 호출자(A4)가 부분결과+error로 Run을 마감한다.

    return outputs[find_output_node(graph)["id"]]


async def run_node(node: dict, deps, upstream: dict, emit, model_override=None, timeout: float | None = None):
    """노드 1개를 종류별로 실행하고, 시작/종료 상태를 emit한다(§7).

    - Input: LLM 호출 없음. deps로 기여할 뿐이라 출력은 None(상류 수집에서 제외됨).
    - Output: 상류(직속 Agent 출력들)를 {label: output}로 집계 → final_result.
    - Agent: build_agent로 범용 Agent를 만들어 1회 실행(agent.run) + 요약지표 기록.
    """
    nid, ntype = node["id"], node["type"]
    # 실행 '그 순간'의 표시 이름을 모든 이벤트에 함께 박제한다 → 로그가 그래프 변경과 무관히
    # 자기 이름을 갖는다(node_label). 매 emit에 label을 끼우는 얇은 래퍼로 호출부를 단순하게.
    label = node_label(node)

    async def emit_state(event: str, data: dict) -> None:
        await emit(nid, event, {"label": label, **data})

    await emit_state(EVENT_NODE_STATUS, {"status": STATUS_RUNNING})

    if ntype == INPUT:
        await emit_state(EVENT_NODE_STATUS, {"status": STATUS_DONE, "output": None})
        return None

    if ntype == OUTPUT:
        result = dict(upstream)  # 상류 Agent 출력들을 label 키로 모은 집계
        await emit_state(EVENT_NODE_STATUS, {"status": STATUS_DONE, "output": result})
        return result

    if ntype == AGENT:
        # 잘못된 model 접두사('openai:')면 build_agent가 ValueError → execute가 잡아 이 노드만 error로 만든다.
        agent = build_agent(node["data"])
        node_deps = replace(deps, upstream=upstream)  # 이 노드만의 상류를 실은 deps 사본
        user_prompt = node["data"].get("userPrompt") or DEFAULT_USER_PROMPT

        t0 = perf_counter()
        # 비용 안전핀: 노드 전체(재시도·검증·HTTP 호출 포함)의 wall-clock 상한. 초과하면
        # asyncio.timeout이 task를 취소해 진행 중인 HTTP 요청까지 끊고 TimeoutError를 던진다
        # → execute의 except가 이 노드를 error로 마감. timeout=None이면 무제한(no-op: CLI·기존 테스트).
        async with asyncio.timeout(timeout):
            result = await agent.run(user_prompt, deps=node_deps, model=model_override)
        duration_ms = int((perf_counter() - t0) * 1000)

        metrics = compute_metrics(result, node["data"]["model"], duration_ms)
        # 어떤 툴이 어떤 인자로 호출돼 무엇을 반환했는지(§4·§7). 빈 리스트면 키 자체를 빼 → 툴 없는
        # Agent는 기존 done 페이로드와 동일(하위호환). NodeState extra="ignore"라 키가 없으면 필드도 안 생긴다.
        tool_calls = extract_tool_calls(result)
        # status:done을 함께 실어 폴링이 "노드별 최신 status"를 모든 노드에서 동일하게 읽게 한다.
        done_data = {"status": STATUS_DONE, "output": result.output, **metrics}
        if tool_calls:
            done_data["tool_calls"] = tool_calls
        await emit_state(EVENT_DONE, done_data)
        return result.output

    raise ValueError(f"알 수 없는 노드 타입: {ntype!r}")
