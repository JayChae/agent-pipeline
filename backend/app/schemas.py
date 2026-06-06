"""API 요청/응답 모델 — FastAPI 라우트의 입력 검증·출력 형태(§6).

DB 테이블(models.py)과 분리합니다: 테이블은 "저장 형태", 여기 스키마는 "주고받는 형태".
프론트(axios)가 의존하는 계약이라 필드를 함부로 바꾸지 않습니다.
"""

from typing import Any

from pydantic import BaseModel


class RunStartRequest(BaseModel):
    """POST /api/runs/start 의 바디 — 어떤 파이프라인을 어떤 입력으로 실행할지."""

    pipeline_id: int
    inputs: dict[str, Any]   # {fieldId: value}


class RunStartResponse(BaseModel):
    """start의 즉시 응답 — 만들어진 Run의 id만 돌려준다(실행은 백그라운드에서 진행)."""

    run_id: int


class NodeState(BaseModel):
    """폴링 응답에서 노드 1개의 최신 상태. LogEvent.data를 그대로 펼친 모양이라
    done 행에만 채워지는 필드(output·tokens 등)는 전부 선택값으로 둔다.

    주의: pydantic 기본값(extra="ignore")이라 여기 정의되지 않은 LogEvent.data 키는
    이 응답에서 조용히 사라진다. 새 이벤트 필드를 emit에 추가할 때(예: Phase 2 Router의
    status="skipped", Phase 6 도구 관련 키)는 프론트에 보이도록 여기에도 필드를 같이 추가할 것."""

    status: str                       # running | done | error
    output: Any | None = None
    tokens: int | None = None
    cost: float | None = None
    duration_ms: int | None = None
    attempts: int | None = None
    message: str | None = None        # error 이벤트의 실패 사유(그 외 이벤트엔 없음)


class RunStatusResponse(BaseModel):
    """GET /api/runs/{id} 의 응답 — run 전체 상태 + 노드별 최신 상태(폴링용)."""

    run_id: int
    status: str                       # running | done | error
    final_result: dict | None = None
    error: str | None = None
    total_tokens: int
    total_cost: float
    nodes: dict[str, NodeState]       # {node_id: NodeState} — since 이후 바뀐 노드만(없으면 전체)
    cursor: int                       # 받은 이벤트 중 가장 큰 seq → 다음 폴링의 since로 넘긴다
