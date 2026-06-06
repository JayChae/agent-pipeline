from collections.abc import Generator
from pathlib import Path

from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy import event

# dev.db를 "이 파일 기준" 절대경로로 고정 → 어디서 uvicorn을 켜든 같은 DB를 봅니다.
# db.py는 backend/app/ 안에 있으므로 parent.parent = backend/ 입니다.
DB_PATH = Path(__file__).resolve().parent.parent / "dev.db"
DATABASE_URL = f"sqlite:///{DB_PATH}"

def make_engine(database_url: str):
    """엔진 생성 + 연결마다 PRAGMA(busy_timeout·foreign_keys)를 거는 listener를 부착.

    운영(dev.db)과 테스트(임시 DB)가 **같은 잠금/FK 설정**을 쓰도록 한곳에서 만듭니다.
    (listener는 엔진 인스턴스에 묶이므로, 테스트가 새 엔진을 만들 땐 이 함수를 써야
     busy_timeout/foreign_keys가 실제로 적용됩니다.)

    - check_same_thread=False : FastAPI는 여러 스레드에서 DB를 쓰는데 SQLite 기본 빗장을 풉니다.
    - busy_timeout·foreign_keys는 "연결마다" 다시 켜야 하는 PRAGMA라 listener로 처리.
      (WAL은 DB 파일에 박히는 영속 설정이라 여기 말고 init_db에서 1회만.)
    """
    eng = create_engine(database_url, connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA busy_timeout=5000")  # 잠겨 있으면 5초까지 대기 후 에러
            cursor.execute("PRAGMA foreign_keys=ON")    # FK 강제(SQLite는 기본 OFF)
        finally:
            cursor.close()                              # PRAGMA가 실패해도 커서는 닫음

    return eng


engine = make_engine(DATABASE_URL)


def init_db() -> None:
    # models를 먼저 import 해야 테이블들이 metadata에 등록됩니다.
    from app import models  # noqa: F401  (등록 목적의 import)
    # WAL은 DB 파일에 한 번 박히는 영속 설정 → 시작 시 1회만 켭니다.
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode=WAL")
    # 없는 테이블만 생성(컬럼 변경 마이그레이션은 못 함 → 나중에 Alembic)
    SQLModel.metadata.create_all(engine)


def get_session() -> Generator[Session, None, None]:
    # "쓸 때마다 짧게 열고 닫기" 원칙. A4 라우트에서 Depends로 사용.
    with Session(engine) as session:
        yield session
