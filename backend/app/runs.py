"""실행 API — executor를 FastAPI 백그라운드 task로 감싸고 폴링/취소/타임아웃을 붙인다(§6·§11).

설계 근거: Architecture.md §7(실행 배관) — start가 Run을 만들고 executor를 백그라운드로 띄운 뒤
{run_id}를 즉시 반환, 프론트는 GET으로 ~1초 폴링. executor는 DB를 모르므로 여기서 감싸기만 한다.

핵심:
- task 핸들을 모듈 레벨 dict[run_id, Task]에 보관 → GC로 사라지지 않게 + cancel이 run_id로 찾게.
- 마감(성공/실패/취소)은 _run_in_background가 책임진다(executor는 예외만 올려보냄).
"""

import asyncio
import os

import anyio
from fastapi import APIRouter, HTTPException
from sqlmodel import Session, select

from app.db import engine
from app.executor import execute
from app.graph import graph_error, validate_inputs
from app.models import (
    EVENT_DONE,
    EVENT_ERROR,
    EVENT_NODE_STATUS,
    LogEvent,
    Pipeline,
    Run,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_RUNNING,
    utc_now,
)
from app.runlog import make_emit
from app.schemas import (
    NodeState,
    RunStartRequest,
    RunStartResponse,
    RunStatusResponse,
    RunSummary,
)

router = APIRouter(prefix="/api/runs", tags=["runs"])

# 실행 중인 백그라운드 task들. run_id로 찾아 cancel하고, GC로 회수되지 않게 강한 참조를 유지한다.
_tasks: dict[int, asyncio.Task] = {}

def _env_timeout() -> float:
    """RUN_TIMEOUT_SECONDS(.env)를 초로 읽는다. 비었거나 0 이하·숫자가 아니면 기본 120으로 폴백.

    (`float(... or 120)`은 '0'·'abc'를 못 거른다 — '0'은 즉시 타임아웃, 'abc'는 import 시 크래시.)
    """
    raw = os.getenv("RUN_TIMEOUT_SECONDS")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return 120.0
    return value if value > 0 else 120.0


# 비용 안전핀: Agent 1회 호출 제한 시간(초). SDK 기본(~600초)보다 짧게(§11). .env로 덮어쓰기 가능.
RUN_TIMEOUT_SECONDS = _env_timeout()

# 테스트 주입 seam(코드베이스 관행: app.runlog.engine처럼 monkeypatch). 운영에선 None=노드 자기 모델.
_MODEL_OVERRIDE = None

# 이벤트 종류만으로 정해지는 노드 status. data에 status가 없는 구버전·비정상 행을 만나도
# 폴링이 500나지 않게 event로 보정하는 기본값(정상 행은 data의 status가 그대로 우선).
_EVENT_STATUS = {
    EVENT_DONE: STATUS_DONE,
    EVENT_ERROR: STATUS_ERROR,
    EVENT_NODE_STATUS: STATUS_RUNNING,
}


def _prepare_run(pipeline_id: int, inputs: dict) -> tuple[int, dict]:
    """파이프라인 조회 → 입력 검증 → Run 생성을 한 세션(=한 트랜잭션)에서 처리한다.

    조회와 생성을 한 세션에 묶어, 그 사이 파이프라인이 지워지는 빈틈(TOCTOU)을 없앤다.
    실패는 HTTPException으로 던진다(스레드에서 던져도 FastAPI가 받아 4xx로 응답한다):
    - 파이프라인 없음 → 404
    - 입력계약 위반(inputSchema 불일치) → 422
    반환: (run_id, graph) — graph는 백그라운드 실행에 그대로 넘긴다.
    """
    with Session(engine) as s:                          # 짧은 세션 = 한 트랜잭션
        pipeline = s.get(Pipeline, pipeline_id)
        # soft-deleted 파이프라인은 "없는 것"으로 취급 — 삭제된 워크플로우로 새 실행을 시작할 수 없다.
        # (기존 Run의 FK는 그대로 유지되므로 감사 기록엔 영향 없음.)
        if pipeline is None or pipeline.deleted_at is not None:
            raise HTTPException(status_code=404, detail="pipeline을 찾을 수 없습니다.")
        # graph 컬럼이 NULL이어도 None 대신 빈 그래프로 둔다(존재하는데 404로 오인하지 않게 —
        # 실행 시 validate_graph가 '빈 그래프'로 명확히 거부한다).
        graph = pipeline.graph or {"nodes": [], "edges": []}

        # 구조계약: 실행 불가능한 모양의 그래프(Input/Output 개수·사이클·Agent model 누락 등)는
        # Run을 만들기 전에 422로 거부한다(유령 Run 방지). 입력 검증보다 '먼저' 둔다 — 그래프가
        # 망가지면 validate_inputs가 None(검증 스킵)을 돌려주므로(graph.py), 구조 검사가 그
        # 빈틈의 게이트다. execute()도 내부에서 validate_graph를 다시 부른다(§13 워커 자기방어)
        # → 이건 '추가' 게이트지 대체가 아니다.
        struct_error = graph_error(graph)
        if struct_error is not None:
            raise HTTPException(status_code=422, detail=struct_error)

        # 입력계약(Phase 1): inputSchema와 안 맞는 입력은 Run을 만들기 전에 422로 거부한다.
        error = validate_inputs(graph, inputs)
        if error is not None:
            raise HTTPException(status_code=422, detail=error)

        run = Run(pipeline_id=pipeline_id, inputs=inputs)
        s.add(run)
        s.commit()
        s.refresh(run)
        return run.id, graph


def _partial(e: Exception) -> dict:
    """실패한 예외에서 executor가 붙여둔 부분 결과를 꺼낸다(어디까지 됐고 어디서 멈췄는지)."""
    return {
        "partial": getattr(e, "partial_outputs", {}),
        "failed_node": getattr(e, "failed_node", None),
    }


async def _finish(run_id: int, status: str, *, error: str | None = None, final_result: dict | None = None):
    """Run을 종료 상태로 마감(짧은 동기 세션 → 스레드로 오프로드, runlog _write와 동일 패턴)."""

    def _write() -> None:
        with Session(engine) as s:
            run = s.get(Run, run_id)
            if run is None:                             # 삭제됐어도 크래시 대신 무시
                return
            run.status = status
            run.error = error
            if final_result is not None:
                run.final_result = final_result
            run.finished_at = utc_now()
            s.add(run)
            s.commit()

    await anyio.to_thread.run_sync(_write)


async def _run_in_background(run_id: int, graph: dict, inputs: dict) -> None:
    """executor를 끝까지 돌리고 결과/실패/취소에 맞춰 Run을 마감한다(이 함수가 마감 담당).

    각 분기는 '무엇으로 마감할지'(status·error·final_result)만 정하고, 실제 쓰기는 맨 끝
    한 곳에서 shield로 한 번만 한다 — 분기마다 _finish를 부르던 중복/누락 위험을 없앤다.
    """
    emit = make_emit(run_id)
    cancelled = False
    try:
        result = await execute(
            graph, inputs, emit,
            model_override=_MODEL_OVERRIDE,
            timeout=RUN_TIMEOUT_SECONDS,
        )
    except asyncio.CancelledError as e:
        cancelled = True
        status, error, final_result = STATUS_ERROR, "실행이 취소되었습니다.", _partial(e)
    except TimeoutError as e:
        # asyncio.timeout 초과(현재 TimeoutError의 유일한 출처). 나중에 Tool 노드가 생겨
        # 다른 곳에서도 TimeoutError가 날 수 있게 되면 여기서 출처 구분이 필요해진다(재검토).
        msg = f"실행이 제한 시간({RUN_TIMEOUT_SECONDS}초)을 초과했습니다."
        status, error, final_result = STATUS_ERROR, msg, _partial(e)
    except Exception as e:
        status, error, final_result = STATUS_ERROR, str(e), _partial(e)
    else:
        status, error, final_result = STATUS_DONE, None, result

    # 어떤 경로든 마감 쓰기는 여기 한 곳. shield로 취소가 마감 도중 끼어들어도 Run이 'running'에 안 남게.
    await asyncio.shield(_finish(run_id, status, error=error, final_result=final_result))
    if cancelled:
        raise asyncio.CancelledError   # task를 'cancelled' 상태로 끝낸다(예외 회수 경고 방지)


@router.post("/start", response_model=RunStartResponse)
async def start_run(req: RunStartRequest) -> RunStartResponse:
    """입력 검증 → Run 생성 → executor 백그라운드 시작 → {run_id} 즉시 반환.

    조회·검증·생성은 _prepare_run이 한 세션에서 처리하고 404/422는 거기서 던진다.
    """
    inputs = req.inputs                                 # executor가 받는 형식(sample_graph SAMPLE_INPUTS와 동일)
    run_id, graph = await anyio.to_thread.run_sync(_prepare_run, req.pipeline_id, inputs)

    def _cleanup(task: asyncio.Task) -> None:
        _tasks.pop(run_id, None)
        # 예외를 회수해 'Task exception was never retrieved' 경고를 막는다(_finish 자체가
        # 실패한 드문 경우 — 그 run은 서버 재시작 시 리퍼가 error로 마감한다).
        if not task.cancelled():
            task.exception()

    task = asyncio.create_task(_run_in_background(run_id, graph, inputs))
    _tasks[run_id] = task
    task.add_done_callback(_cleanup)
    return RunStartResponse(run_id=run_id)


@router.get("", response_model=list[RunSummary])
def list_runs(pipeline_id: int | None = None) -> list[RunSummary]:
    """실행 이력 목록(최신순). pipeline_id를 주면 그 파이프라인의 실행만(없으면 전체).

    로그 목록 화면(/runs)의 데이터원(§6). 노드별 상세는 빼고 요약만 — 상세는 GET /api/runs/{id}로.
    Pipeline을 join해 표시용 이름(pipeline_name)을 함께 싣는다(soft-deleted 파이프라인의 실행도
    이력 보존 차원에서 포함). (sync def → FastAPI가 threadpool에서 실행, pipelines.py와 같은 패턴.)

    주의: 이 라우트("")는 get_run("/{run_id}")보다 먼저 선언한다 — 등록 순서로 매칭되므로
    /api/runs가 /{run_id}로 잘못 잡히지 않게.
    """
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


@router.get("/{run_id}", response_model=RunStatusResponse)
def get_run(run_id: int, since: int = -1) -> RunStatusResponse:
    """폴링: run 전체 상태 + (since 이후) 바뀐 노드. (sync def → FastAPI가 threadpool에서 실행)

    since: 직전에 받은 cursor. 그보다 큰(새로 생긴) seq 이벤트만 노드로 돌려준다(증분 폴링).
        기본 -1이면 모든 이벤트 = 전체 상태(첫 폴링·curl·하위호환). 매 폴링마다 run의
        이벤트를 처음부터 다시 읽지 않아, 노드가 많아져도 폴링 비용이 커지지 않는다.
    """
    with Session(engine) as s:                          # 짧은 세션
        run = s.get(Run, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="run을 찾을 수 없습니다.")
        logs = s.exec(
            select(LogEvent)
            .where(LogEvent.run_id == run_id, LogEvent.seq > since)
            .order_by(LogEvent.seq)
        ).all()

    # seq 오름차순이라 같은 node_id는 뒤 이벤트가 앞을 덮어써 '최신 상태'만 남는다.
    # data의 status를 그대로 쓰되, 없으면 event로 보정(구버전·비정상 행도 500 대신 정상 처리).
    nodes: dict[str, NodeState] = {
        lg.node_id: NodeState(**{"status": _EVENT_STATUS.get(lg.event, STATUS_RUNNING), **lg.data})
        for lg in logs
    }
    # 클라는 받은 cursor를 다음 since로 그대로 넘긴다(그 계약 하에선 since는 항상 실제 seq라
    # 안전). 새 이벤트가 없으면 cursor를 유지한다.
    cursor = logs[-1].seq if logs else since

    return RunStatusResponse(
        run_id=run.id,
        status=run.status,
        final_result=run.final_result,
        error=run.error,
        total_tokens=run.total_tokens,
        total_cost=run.total_cost,
        nodes=nodes,
        cursor=cursor,
    )


@router.post("/{run_id}/cancel")
async def cancel_run(run_id: int) -> dict:
    """실행 중인 백그라운드 task를 취소. 멱등 — 끝났거나 모르는 id면 cancelled=False."""
    task = _tasks.get(run_id)
    if task is None or task.done():                     # 모르는 id이거나 이미 끝난 run
        return {"cancelled": False}
    return {"cancelled": task.cancel()}                 # cancel()은 취소 요청이 걸리면 True
