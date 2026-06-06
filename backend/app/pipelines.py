"""파이프라인 CRUD API — 워크플로우 그래프를 저장·조회·수정·삭제한다(§6).

설계 근거: Architecture.md §6·§10. 프론트 에디터(Phase 7)가 그래프를 저장하려면 이 API가
먼저 필요하다. graph는 React Flow `toObject()`(= {nodes, edges, viewport})를 그대로 담는다.

두 가지 결정:
- 저장 시 구조 검증을 하지 않는다(미완성 초안 저장 허용). 잘못된 그래프는 /runs/start의
  graph_error 게이트가 실행 시점에 422로 막는다 → 여기선 graph_error를 부르지 않는다.
- 삭제는 soft delete(deleted_at 타임스탬프). 행을 지우지 않아 Run(실행 이력)의 FK가 유지되고,
  목록/조회는 deleted_at IS NULL인 것만 보여준다.

핸들러는 전부 sync def + `with Session(engine)` — runs.py의 get_run과 같은 패턴(FastAPI가
sync 핸들러를 자동으로 threadpool에서 돌려 이벤트 루프를 막지 않으므로 anyio가 불필요).
"""

from fastapi import APIRouter, HTTPException
from sqlmodel import Session, select

from app.db import engine
from app.models import Pipeline, utc_now
from app.schemas import (
    PipelineCreateRequest,
    PipelineResponse,
    PipelineSummary,
    PipelineUpdateRequest,
)

router = APIRouter(prefix="/api/pipelines", tags=["pipelines"])


def _to_response(p: Pipeline) -> PipelineResponse:
    """ORM Pipeline → 단건 응답(그래프 포함). from_attributes로 필드를 자동 매핑."""
    return PipelineResponse.model_validate(p)


def _get_active(s: Session, pipeline_id: int) -> Pipeline:
    """id로 활성 파이프라인을 가져온다. 없거나 soft-deleted면 404(조회·수정·삭제 공용 게이트)."""
    p = s.get(Pipeline, pipeline_id)
    if p is None or p.deleted_at is not None:
        raise HTTPException(status_code=404, detail="pipeline을 찾을 수 없습니다.")
    return p


@router.get("", response_model=list[PipelineSummary])
def list_pipelines() -> list[PipelineSummary]:
    """활성 파이프라인 목록(최근 수정 순). soft-deleted 제외 + graph 컬럼은 아예 안 읽어 가볍게."""
    with Session(engine) as s:
        rows = s.exec(
            select(
                Pipeline.id, Pipeline.name, Pipeline.description,
                Pipeline.created_at, Pipeline.updated_at,   # graph 블롭은 목록에 불필요 → 조회 제외
            )
            .where(Pipeline.deleted_at.is_(None))
            .order_by(Pipeline.updated_at.desc())
        ).all()
        return [PipelineSummary.model_validate(r) for r in rows]


@router.post("", status_code=201, response_model=PipelineResponse)
def create_pipeline(req: PipelineCreateRequest) -> PipelineResponse:
    """새 파이프라인 생성. 그래프는 그대로 저장(검증 없음)."""
    with Session(engine) as s:
        p = Pipeline(name=req.name, description=req.description, graph=req.graph)
        s.add(p)
        s.commit()
        s.refresh(p)
        return _to_response(p)


@router.get("/{pipeline_id}", response_model=PipelineResponse)
def get_pipeline(pipeline_id: int) -> PipelineResponse:
    """단건 조회(그래프 포함). 없거나 soft-deleted면 404."""
    with Session(engine) as s:
        return _to_response(_get_active(s, pipeline_id))


@router.put("/{pipeline_id}", response_model=PipelineResponse)
def update_pipeline(pipeline_id: int, req: PipelineUpdateRequest) -> PipelineResponse:
    """부분 수정 — 클라이언트가 보낸 필드만 바꾼다.

    `exclude_unset`으로 '안 보낸 필드'와 '보낸 null'을 구분한다 → description을 명시적 null로
    비울 수 있다(안 보내면 그대로 둔다). 그리고 실제로 값이 바뀐 게 있을 때만 updated_at을
    갱신한다(빈/무변경 PUT이 목록의 '최근 수정순'을 괜히 흔들지 않게).
    """
    with Session(engine) as s:
        p = _get_active(s, pipeline_id)
        dirty = False
        for field, value in req.model_dump(exclude_unset=True).items():   # 클라가 실제로 보낸 필드만
            if getattr(p, field) != value:                                # 값이 진짜 바뀐 것만
                setattr(p, field, value)                                  # graph도 새 값 재할당(제자리 수정 아님)
                dirty = True
        if dirty:                                                         # 변화가 있을 때만 쓰기·갱신
            p.updated_at = utc_now()
            s.add(p)
            s.commit()
            s.refresh(p)
        return _to_response(p)


@router.delete("/{pipeline_id}", status_code=204)
def delete_pipeline(pipeline_id: int) -> None:
    """soft delete — 행을 지우지 않고 deleted_at만 찍는다(실행 이력 FK 보존). 없으면 404."""
    with Session(engine) as s:
        p = _get_active(s, pipeline_id)
        p.deleted_at = utc_now()
        s.add(p)
        s.commit()
