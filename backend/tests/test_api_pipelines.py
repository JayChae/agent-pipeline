"""Pipeline CRUD API(/api/pipelines) end-to-end 검증(§6).

저장↔복원, soft delete(목록/조회에서 제외), 부분 수정, 그리고 soft-deleted 파이프라인으로는
실행을 시작할 수 없음(runs.py 가드)을 HTTP로 확인한다.

DB 격리: test_api_runs.py와 같은 방식 — 임시 파일 DB로 engine을 갈아끼운다. pipelines.py도
engine을 import하므로 monkeypatch 목록에 포함한다.
"""

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel

import app.pipelines
from app.db import make_engine
from app.models import Pipeline
from app.sample_graph import SAMPLE_GRAPH


@pytest.fixture
def client(tmp_path, monkeypatch):
    """임시 DB로 engine을 갈아끼운 TestClient(파이프라인은 API로 직접 만든다)."""
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    SQLModel.metadata.create_all(engine)
    for module in ("app.db", "app.main", "app.runlog", "app.runs", "app.pipelines"):
        monkeypatch.setattr(f"{module}.engine", engine)

    from app.main import app

    with TestClient(app) as c:
        yield c


def _create(c, name="p", graph=None):
    """헬퍼: 파이프라인 하나 생성하고 응답 body를 돌려준다."""
    graph = graph if graph is not None else {"nodes": [], "edges": []}
    r = c.post("/api/pipelines", json={"name": name, "graph": graph})
    assert r.status_code == 201
    return r.json()


def test_create_pipeline(client):
    """POST → 201, id가 매겨지고 graph가 그대로 저장된다(검증 없음)."""
    body = _create(client, name="첫 파이프라인", graph=SAMPLE_GRAPH)
    assert body["id"] is not None
    assert body["name"] == "첫 파이프라인"
    assert body["graph"] == SAMPLE_GRAPH


def test_get_pipeline_roundtrip(client):
    """POST 후 GET → 저장한 그래프가 그대로 복원된다(저장↔복원 핵심 검증)."""
    created = _create(client, name="왕복", graph=SAMPLE_GRAPH)
    r = client.get(f"/api/pipelines/{created['id']}")
    assert r.status_code == 200
    assert r.json()["graph"] == SAMPLE_GRAPH


def test_get_missing_404(client):
    """없는 id 조회 → 404."""
    assert client.get("/api/pipelines/9999").status_code == 404


def test_list_excludes_deleted(client):
    """목록은 활성만 보이고 요약이라 graph 키가 없다. 삭제한 것은 빠진다."""
    keep = _create(client, name="살아있음")
    gone = _create(client, name="삭제됨")
    assert client.delete(f"/api/pipelines/{gone['id']}").status_code == 204

    rows = client.get("/api/pipelines").json()
    ids = [row["id"] for row in rows]
    assert keep["id"] in ids
    assert gone["id"] not in ids
    assert "graph" not in rows[0]          # 목록은 요약(그래프 제외)


def test_update_pipeline(client):
    """PUT로 보낸 필드만 수정되고 updated_at이 갱신된다."""
    created = _create(client, name="옛이름", graph={"nodes": [], "edges": []})
    r = client.put(
        f"/api/pipelines/{created['id']}",
        json={"name": "새이름", "graph": SAMPLE_GRAPH},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "새이름"
    assert body["graph"] == SAMPLE_GRAPH
    assert body["description"] is None              # 안 보낸 필드는 그대로
    assert body["updated_at"] >= created["updated_at"]


def test_update_can_clear_description(client):
    """PUT로 description을 명시적 null로 보내면 비워진다(보낸 null과 생략을 구분)."""
    created = _create(client, name="설명")
    client.put(f"/api/pipelines/{created['id']}", json={"description": "내용"})  # 먼저 채우고
    r = client.put(f"/api/pipelines/{created['id']}", json={"description": None})  # 명시적 null로 비움
    assert r.status_code == 200
    assert r.json()["description"] is None


def test_update_noop_keeps_updated_at(client):
    """값이 안 바뀌는 PUT(같은 값·빈 바디)은 updated_at을 올리지 않는다(목록 순서 안 흔듦)."""
    created = _create(client, name="그대로")
    same = client.put(f"/api/pipelines/{created['id']}", json={"name": "그대로"})  # 같은 값
    assert same.json()["updated_at"] == created["updated_at"]
    empty = client.put(f"/api/pipelines/{created['id']}", json={})                # 빈 바디
    assert empty.json()["updated_at"] == created["updated_at"]


def test_get_null_graph_pipeline_ok(client):
    """graph가 NULL인 행(직접 삽입된 옛 데이터 등)도 500 없이 조회된다(graph=null 허용)."""
    with Session(app.pipelines.engine) as s:          # 픽스처가 갈아끼운 테스트 engine
        p = Pipeline(name="널그래프", graph=None)
        s.add(p)
        s.commit()
        s.refresh(p)
        pid = p.id
    r = client.get(f"/api/pipelines/{pid}")
    assert r.status_code == 200
    assert r.json()["graph"] is None


def test_update_missing_404(client):
    """없는 id 수정 → 404."""
    assert client.put("/api/pipelines/9999", json={"name": "x"}).status_code == 404


def test_delete_soft(client):
    """DELETE → 204, 이후 조회는 404. 이미 삭제된 것 다시 삭제도 404(멱등 아님, 없는 취급)."""
    created = _create(client, name="지울것")
    assert client.delete(f"/api/pipelines/{created['id']}").status_code == 204
    assert client.get(f"/api/pipelines/{created['id']}").status_code == 404
    assert client.delete(f"/api/pipelines/{created['id']}").status_code == 404


def test_start_run_on_deleted_pipeline_404(client):
    """soft-deleted 파이프라인으로는 실행을 시작할 수 없다(runs.py 가드)."""
    created = _create(client, name="실행불가", graph=SAMPLE_GRAPH)
    client.delete(f"/api/pipelines/{created['id']}")
    r = client.post(
        "/api/runs/start",
        json={"pipeline_id": created["id"], "inputs": {"input": "작년쯤"}},
    )
    assert r.status_code == 404
