"""실행 엔진 — 그래프를 위상정렬 순서대로 노드 1개씩 실행하는 단일 seam(§7).

설계 근거: Architecture.md §7(execute pseudocode + run_node 분기).
execute는 **DB를 모른다** — 상태 기록은 인자로 받은 `emit`만 한다(runlog.make_emit).
그래서 A4(FastAPI 백그라운드 task)·§13(워커)이 이 함수를 그대로 재사용한다.
"""

from dataclasses import replace
from time import perf_counter

from app.agent_factory import build_agent
from app.graph import (
    AGENT,
    INPUT,
    OUTPUT,
    build_deps,
    find_input_node,
    find_output_node,
    gather_upstream_outputs,
    topo_sort,
    validate_graph,
)
from app.metrics import compute_metrics
from app.models import (
    EVENT_DONE,
    EVENT_ERROR,
    EVENT_NODE_STATUS,
    STATUS_DONE,
    STATUS_RUNNING,
)

# Agent에 넘기는 사용자 메시지의 기본값. "무엇을 하라"는 systemPrompt가, 데이터는 deps가
# 담으므로 사용자 메시지는 얇은 트리거면 충분(§7). 노드가 userPrompt를 지정하면 그걸 쓴다.
DEFAULT_USER_PROMPT = "위 맥락(질문지·답변·이전 단계 결과)을 바탕으로 지시된 작업을 수행하세요."


async def execute(graph: dict, inputs: dict, emit, model_override=None) -> dict:
    """그래프를 끝까지 실행하고 Output 노드의 집계 결과(final_result)를 반환(§7).

    인자:
        graph: {"nodes": [...], "edges": [...]} (React Flow toObject())
        inputs: {"answers": {questionId: answerText}} — 실행 시 답변(우 패널 샘플보다 우선)
        emit: async (node_id, event, data) — 상태/결과를 기록(보통 runlog.make_emit)
        model_override: 테스트/CLI에서 TestModel 등을 주입(기본 None=노드 자기 모델 사용)
    """
    validate_graph(graph)
    nodes_by_id = {n["id"]: n for n in graph["nodes"]}
    order = topo_sort(graph["nodes"], graph["edges"])
    deps = build_deps(find_input_node(graph), inputs)

    outputs: dict = {}
    for node in order:
        upstream = gather_upstream_outputs(node, graph["edges"], outputs, nodes_by_id)
        try:
            outputs[node["id"]] = await run_node(node, deps, upstream, emit, model_override)
        except Exception as e:
            # 중간 노드 실패 → 지금까지의 출력을 보존하고(부분 결과) 어디서 멈췄는지 남긴다.
            e.partial_outputs = outputs
            e.failed_node = node["id"]
            await emit(node["id"], EVENT_ERROR, {"message": str(e)})
            raise  # 파이프라인 중단 — 호출자(A4)가 부분결과+error로 Run을 마감한다.

    return outputs[find_output_node(graph)["id"]]


async def run_node(node: dict, deps, upstream: dict, emit, model_override=None):
    """노드 1개를 종류별로 실행하고, 시작/종료 상태를 emit한다(§7).

    - Input: LLM 호출 없음. deps로 기여할 뿐이라 출력은 None(상류 수집에서 제외됨).
    - Output: 상류(직속 Agent 출력들)를 {label: output}로 집계 → final_result.
    - Agent: build_agent로 범용 Agent를 만들어 1회 실행(agent.run) + 요약지표 기록.
    """
    nid, ntype = node["id"], node["type"]
    await emit(nid, EVENT_NODE_STATUS, {"status": STATUS_RUNNING})

    if ntype == INPUT:
        await emit(nid, EVENT_NODE_STATUS, {"status": STATUS_DONE, "output": None})
        return None

    if ntype == OUTPUT:
        result = dict(upstream)  # 상류 Agent 출력들을 label 키로 모은 집계
        await emit(nid, EVENT_NODE_STATUS, {"status": STATUS_DONE, "output": result})
        return result

    if ntype == AGENT:
        # 잘못된 출력 스키마면 build_agent가 ValueError → execute가 잡아 이 노드만 error로 만든다.
        agent = build_agent(node["data"])
        node_deps = replace(deps, upstream=upstream)  # 이 노드만의 상류를 실은 deps 사본
        user_prompt = node["data"].get("userPrompt") or DEFAULT_USER_PROMPT

        t0 = perf_counter()
        result = await agent.run(user_prompt, deps=node_deps, model=model_override)
        duration_ms = int((perf_counter() - t0) * 1000)

        metrics = compute_metrics(result, node["data"]["model"], duration_ms)
        # status:done을 함께 실어 폴링이 "노드별 최신 status"를 모든 노드에서 동일하게 읽게 한다.
        await emit(nid, EVENT_DONE, {"status": STATUS_DONE, "output": result.output, **metrics})
        return result.output

    raise ValueError(f"알 수 없는 노드 타입: {ntype!r}")
