"""실행 기록(LogEvent) — executor의 `emit`을 만든다(노드 상태/결과를 DB 1행으로).

설계 근거: Architecture.md §7(emit = LogEvent 1행, 짧은 세션).
executor는 DB를 모른다 — DB에 쓰는 일은 **여기(make_emit)** 와 호출자만 한다. 그래서
같은 executor를 A4(FastAPI 백그라운드 task)·§13(워커)이 그대로 재사용한다.
(요약지표 계산은 순수 함수라 metrics.py에 따로 둔다.)
"""

import itertools

import anyio
from sqlmodel import Session

from app.db import engine
from app.models import EVENT_DONE, LogEvent, Run


def make_emit(run_id: int):
    """이 run에 LogEvent 1행씩 기록하는 async `emit`을 만들어 반환(§7).

    seq는 run 안에서 1씩 증가하는 순번(재생 정렬용). run 1개 = 백그라운드 task 1개라
    emit이 순차로만 불리므로(execute가 await으로 하나씩) in-process 카운터로 충분하다.
    """
    seq = itertools.count()

    async def emit(node_id: str, event: str, data: dict) -> None:
        n = next(seq)

        def _write() -> None:
            with Session(engine) as s:          # 쓸 때만 잠깐 여는 짧은 세션(SQLite 락 회피)
                s.add(LogEvent(run_id=run_id, seq=n, node_id=node_id, event=event, data=data))
                if event == EVENT_DONE:         # Agent 완료 행에만 토큰·비용이 있다 → run 합계 누적
                    run = s.get(Run, run_id)
                    if run is not None:         # run이 삭제됐거나 id가 잘못돼도 크래시 대신 건너뜀
                        run.total_tokens += data.get("tokens", 0)
                        run.total_cost += data.get("cost", 0.0)
                        s.add(run)
                s.commit()

        await anyio.to_thread.run_sync(_write)  # 동기 DB 작업을 별도 스레드로 오프로드(§7)

    return emit
