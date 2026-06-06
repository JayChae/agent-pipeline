from datetime import datetime, timezone

from sqlmodel import SQLModel, Field, Column, JSON
from sqlalchemy import Index


# Run.status가 가질 수 있는 값. 문자열을 여기저기 직접 쓰면 오타("runing" 등)가
# 조용히 안 맞으므로, 한곳에서 정의해 공유합니다.
STATUS_RUNNING = "running"
STATUS_DONE = "done"
STATUS_ERROR = "error"

# LogEvent.event이 가질 수 있는 값(기록의 "종류"). status(노드의 "상태")와 글자가
# 겹치기도 하지만 의미가 다릅니다: event는 "무슨 종류의 기록인가",
# status는 data 안의 "노드가 지금 어떤 상태인가". 둘 다 한곳에서 정의해 오타를 막습니다.
EVENT_NODE_STATUS = "node_status"   # 노드 상태 변화(running/done) 기록
EVENT_DONE = "done"                 # Agent 실행 완료 + 요약지표(토큰·비용 등)
EVENT_ERROR = "error"               # 노드 실행 중 예외


def utc_now() -> datetime:
    # SQLite는 타임존을 저장하지 못해(읽으면 naive로 돌아옴) tz가 섞이면 비교 시
    # TypeError가 납니다 → 처음부터 tzinfo 없는 UTC(naive)로 통일합니다.
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Pipeline(SQLModel, table=True):       # 저장된 워크플로우
    id: int | None = Field(default=None, primary_key=True)
    name: str
    description: str | None = None
    graph: dict = Field(sa_column=Column(JSON))   # {nodes, edges, viewport}
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    # soft delete 마커: NULL이면 활성, 값이 있으면 "삭제됨". 행을 실제로 지우지 않아
    # Run.pipeline_id FK(실행 이력)가 유지되고, 목록/조회는 NULL인 것만 보여준다.
    deleted_at: datetime | None = Field(default=None)


class Run(SQLModel, table=True):            # 1회 실행
    id: int | None = Field(default=None, primary_key=True)
    pipeline_id: int = Field(foreign_key="pipeline.id", index=True)
    status: str = STATUS_RUNNING            # running | done | error
    inputs: dict = Field(default_factory=dict, sa_column=Column(JSON))
    final_result: dict | None = Field(default=None, sa_column=Column(JSON))
    error: str | None = None
    total_tokens: int = 0
    total_cost: float = 0.0
    created_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None


class LogEvent(SQLModel, table=True):       # 실행 이벤트 1개 = 1행
    # 폴링/재생은 항상 "한 run의 이벤트를 seq 순으로" 읽는다 → (run_id, seq) 복합 인덱스로
    # 증분 조회(seq > since)를 인덱스만으로 처리(run_id 단독 조회도 이 인덱스가 커버).
    __table_args__ = (Index("ix_logevent_run_seq", "run_id", "seq"),)

    id: int | None = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="run.id")   # 단독 index 제거 — 위 복합 인덱스가 대신함
    seq: int                                # run 내 증가 순번(재생 정렬용)
    node_id: str
    event: str                              # node_status | tool | done | error
    data: dict = Field(sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utc_now)
