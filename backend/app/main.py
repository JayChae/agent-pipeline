import os
from contextlib import asynccontextmanager

import anyio
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, select

from app.db import engine, init_db
from app.models import Run, STATUS_RUNNING, STATUS_ERROR, utc_now
from app.pipelines import router as pipelines_router
from app.runs import router as runs_router

# .env를 import 시점에 로드합니다(아래 CORS·이후 API 키가 모듈 로드 직후 필요).
load_dotenv()

# 프론트 주소. 배포·팀원 환경이 다르면 .env의 FRONTEND_ORIGIN으로 덮어씁니다.
# (값이 없거나 빈 문자열이면 기본 localhost:5173 — `or`가 빈 문자열도 걸러냄)
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN") or "http://localhost:5173"


def _reap_orphan_runs() -> None:
    # 부팅 시 아직 "running"인 Run = 지난 서버가 도중에 죽어 남은 유령 실행.
    # (MVP는 단일 프로세스라 부팅 시점의 running은 무조건 끊긴 것) → error로 마감.
    with Session(engine) as session:
        orphans = session.exec(select(Run).where(Run.status == STATUS_RUNNING)).all()
        for run in orphans:
            run.status = STATUS_ERROR
            run.error = "서버 재시작으로 실행이 중단되었습니다."
            run.finished_at = utc_now()
            session.add(run)
        session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()            # dev.db + 테이블 생성(없을 때만) + WAL 1회
    # 리퍼는 동기 DB 작업이라 DB가 잠겨 있으면 최대 5초(busy_timeout) 멈출 수
    # 있습니다 → 이벤트 루프를 막지 않도록 별도 스레드에서 실행.
    await anyio.to_thread.run_sync(_reap_orphan_runs)
    yield                # (종료 시 정리할 게 생기면 여기에)


# uvicorn이 "app.main:app"로 이 변수를 찾아 실행합니다.
app = FastAPI(title="agent-system", lifespan=lifespan)

# 프론트(기본 http://localhost:5173)에서 API 호출 허용 (없으면 axios 폴링/CRUD가 막힘)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 실행 API(start/폴링/cancel) 등록.
app.include_router(runs_router)

# 파이프라인 CRUD API(저장/목록/조회/수정/삭제) 등록.
app.include_router(pipelines_router)


# 서버가 살아있는지 확인하는 가장 단순한 라우트(검증용).
@app.get("/")
def health():
    return {"status": "ok"}
