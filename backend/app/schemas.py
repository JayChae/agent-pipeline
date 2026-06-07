"""API 요청/응답 모델 — FastAPI 라우트의 입력 검증·출력 형태(§6).

DB 테이블(models.py)과 분리합니다: 테이블은 "저장 형태", 여기 스키마는 "주고받는 형태".
프론트(axios)가 의존하는 계약이라 필드를 함부로 바꾸지 않습니다.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class RunStartRequest(BaseModel):
    """POST /api/runs/start 의 바디 — 어떤 파이프라인을 어떤 입력으로 실행할지."""

    pipeline_id: int
    inputs: dict[str, Any]   # {"input": "<자유 텍스트>"} — 약속된 키 하나(단순화 v3)


class RunStartResponse(BaseModel):
    """start의 즉시 응답 — 만들어진 Run의 id만 돌려준다(실행은 백그라운드에서 진행)."""

    run_id: int


class ToolCall(BaseModel):
    """done 이벤트에 실리는 도구 호출 1건 — 이름·인자·반환(§4). LogEvent.data(JSON)에서 그대로 복원."""

    name: str
    args: dict
    result: str | None = None         # 짝지어진 반환이 없으면(드묾) None


class NodeState(BaseModel):
    """폴링 응답에서 노드 1개의 최신 상태. LogEvent.data를 그대로 펼친 모양이라
    done 행에만 채워지는 필드(output·tokens 등)는 전부 선택값으로 둔다.

    주의: pydantic 기본값(extra="ignore")이라 여기 정의되지 않은 LogEvent.data 키는
    이 응답에서 조용히 사라진다. 새 이벤트 필드를 emit에 추가할 때(예: Phase 2 Router의
    status="skipped")는 프론트에 보이도록 여기에도 필드를 같이 추가할 것
    (도구 호출 tool_calls는 이 규칙대로 아래에 추가됨 — Phase 6)."""

    status: str                       # running | done | error
    label: str | None = None          # 실행 당시의 표시 이름(node_label) — 로그 상세가 UUID 대신 보여준다
    output: Any | None = None
    tokens: int | None = None
    cost: float | None = None
    duration_ms: int | None = None
    attempts: int | None = None
    message: str | None = None        # error 이벤트의 실패 사유(그 외 이벤트엔 없음)
    tool_calls: list[ToolCall] | None = None   # 이 노드가 호출한 도구들(없으면 키 없음→None). 실행 화면 노출


class RunStatusResponse(BaseModel):
    """GET /api/runs/{id} 의 응답 — run 전체 상태 + 노드별 최신 상태(폴링용)."""

    run_id: int
    status: str                       # running | done | error
    inputs: dict[str, Any]            # 이 실행에 넣은 입력({"input": "<자유 텍스트>"}) — 상세에서 '입력'으로 보여준다
    final_result: dict | None = None
    error: str | None = None
    total_tokens: int
    total_cost: float
    nodes: dict[str, NodeState]       # {node_id: NodeState} — since 이후 바뀐 노드만(없으면 전체)
    cursor: int                       # 받은 이벤트 중 가장 큰 seq → 다음 폴링의 since로 넘긴다


class RunSummary(BaseModel):
    """GET /api/runs 목록의 한 행 — 실행 1건 요약(노드별 상세는 빼고 가볍게, 로그 목록 화면용).

    Pipeline을 join해 pipeline_name을 함께 싣는다(목록 표시용). soft-deleted 파이프라인의
    실행도 이력 보존 차원에서 포함된다(Run.pipeline_id FK가 살아 있어 join이 성립).
    """

    # Run/Pipeline join Row에서 속성으로 바로 검증(PipelineSummary와 같은 패턴).
    model_config = ConfigDict(from_attributes=True)

    id: int
    pipeline_id: int
    pipeline_name: str
    status: str                       # running | done | error
    created_at: datetime
    finished_at: datetime | None = None
    total_tokens: int
    total_cost: float


# ── Pipeline CRUD (§6) ────────────────────────────────────────────────────────
# graph = React Flow toObject() = {nodes, edges, viewport}. 저장 시 구조 검증은 하지 않는다
# (미완성 초안 저장 허용). 잘못된 그래프는 /runs/start의 graph_error 게이트가 실행 시 막는다.

class PipelineCreateRequest(BaseModel):
    """POST /api/pipelines 의 바디 — 새 파이프라인 생성."""

    name: str
    description: str | None = None
    graph: dict                       # {nodes, edges, viewport}


class PipelineUpdateRequest(BaseModel):
    """PUT /api/pipelines/{id} 의 바디 — 보낸 필드만 수정(부분 업데이트)."""

    name: str | None = None
    description: str | None = None
    graph: dict | None = None


class PipelineSummary(BaseModel):
    """GET /api/pipelines 목록의 한 행 — 그래프는 빼고 가볍게(목록 화면용)."""

    # ORM Pipeline 행(또는 컬럼 Row)에서 속성으로 바로 검증 → model_validate(p)로 매핑(손수 복사 제거).
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None
    created_at: datetime
    updated_at: datetime


class PipelineResponse(PipelineSummary):
    """단건 조회/생성/수정 응답 — 요약 + 그래프 전체.

    graph는 보통 dict지만, DB의 graph 컬럼이 nullable이라(직접 삽입된 옛 행 등) None일 수
    있다 → None을 허용해 그런 행 조회가 500나지 않게 한다(runs.py가 NULL graph를 다루는 것과 같은 취지)."""

    graph: dict | None = None
