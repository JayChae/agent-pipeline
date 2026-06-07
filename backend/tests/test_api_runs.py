"""A4 검증 — /api/runs/* (start → 폴링 → cancel / timeout)를 HTTP로 end-to-end 확인(§6·§11).

API 키 없이 검증한다:
- 정상: TestModel을 백그라운드 실행에 주입(app.runs._MODEL_OVERRIDE) → running→done, 재질문 저장.
- 취소/타임아웃: 일부러 오래 자는 FunctionModel을 주입 → cancel / asyncio.timeout으로 중단.

DB 격리: dev.db 대신 임시 파일 DB를 쓰되, engine을 import해 둔 모든 모듈
(app.db·app.main·app.runlog·app.runs)에서 한꺼번에 갈아끼운다.
(인메모리 sqlite는 백그라운드 task가 다른 스레드에서 새 연결을 열면 빈 DB가 보이므로 파일 DB 사용.)
"""

import time

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel
from sqlmodel import Session, SQLModel

from app.db import make_engine
from app.models import Pipeline, STATUS_DONE, STATUS_ERROR, STATUS_RUNNING
from app.sample_graph import SAMPLE_GRAPH as GRAPH


def _sleeping_model(seconds: float) -> FunctionModel:
    """오래 자다가(취소/타임아웃 대상) 유효한 재질문 출력을 내는 FunctionModel."""

    async def fn(messages, info: AgentInfo) -> ModelResponse:
        import asyncio

        await asyncio.sleep(seconds)
        tool = info.output_tools[0].name
        args = {"missing_info": "x", "followup_questions": ["q"]}
        return ModelResponse(parts=[ToolCallPart(tool_name=tool, args=args)])

    return FunctionModel(fn)


def _poll(client, run_id, done, tries=200, delay=0.02):
    """GET /api/runs/{id}를 done(body)가 True가 될 때까지 폴링하고 마지막 body를 반환."""
    body = None
    for _ in range(tries):
        body = client.get(f"/api/runs/{run_id}").json()
        if done(body):
            return body
        time.sleep(delay)
    return body


@pytest.fixture
def client(tmp_path, monkeypatch):
    """임시 DB로 engine을 갈아끼운 TestClient + 미리 저장된 Pipeline id를 함께 준다."""
    # 운영과 같은 팩토리로 만들어 busy_timeout·foreign_keys PRAGMA까지 동일하게 적용.
    # (check_same_thread=False도 포함 — 백그라운드 task가 다른 스레드에서 접근하므로 필요.)
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    SQLModel.metadata.create_all(engine)
    for module in ("app.db", "app.main", "app.runlog", "app.runs", "app.pipelines"):
        monkeypatch.setattr(f"{module}.engine", engine)

    with Session(engine) as s:                      # 실행할 파이프라인 1행(Input→Agent→Output)
        pipe = Pipeline(name="t", graph=GRAPH)
        s.add(pipe)
        s.commit()
        s.refresh(pipe)
        pipeline_id = pipe.id

    from app.main import app

    with TestClient(app) as c:                      # context 진입이 lifespan(init_db·reaper) 실행
        yield c, pipeline_id


def test_start_poll_done(client, monkeypatch):
    """정상: start → run_id → 폴링하면 running→done, final_result에 재질문 dict가 저장된다."""
    c, pipeline_id = client
    monkeypatch.setattr("app.runs._MODEL_OVERRIDE", TestModel())

    r = c.post("/api/runs/start", json={"pipeline_id": pipeline_id, "inputs": {"q1": "작년쯤"}})
    assert r.status_code == 200
    run_id = r.json()["run_id"]

    body = _poll(c, run_id, lambda b: b["status"] in (STATUS_DONE, STATUS_ERROR))
    assert body["status"] == STATUS_DONE
    # 노드별 최신 상태가 폴링에 보인다(Agent 노드 done).
    assert body["nodes"]["ag"]["status"] == STATUS_DONE
    # Output 집계 = {"재질문생성": {재질문 dict}} 가 final_result에 저장됨.
    assert {"missing_info", "followup_questions"} <= body["final_result"]["재질문생성"].keys()
    assert body["total_tokens"] > 0


def test_incremental_polling(client, monkeypatch):
    """증분 폴링: since 이후 새 이벤트(노드)만 반환, 새 게 없으면 cursor 유지·빈 nodes."""
    c, pipeline_id = client
    monkeypatch.setattr("app.runs._MODEL_OVERRIDE", TestModel())

    run_id = c.post(
        "/api/runs/start", json={"pipeline_id": pipeline_id, "inputs": {"q1": "작년쯤"}}
    ).json()["run_id"]

    # since 없이 끝까지 폴링 → 전체 노드 + cursor.
    full = _poll(c, run_id, lambda b: b["status"] == STATUS_DONE)
    assert set(full["nodes"]) == {"in", "ag", "out"}
    cursor = full["cursor"]

    # since=cursor → 새 이벤트 없음(빈 nodes), cursor 그대로, run 레벨은 계속 온다.
    delta = c.get(f"/api/runs/{run_id}?since={cursor}").json()
    assert delta["nodes"] == {}
    assert delta["cursor"] == cursor
    assert delta["status"] == STATUS_DONE

    # since=cursor-1 → 마지막 이벤트 1건만 = 마지막 노드(out)만 반환(증분 동작 확인).
    last = c.get(f"/api/runs/{run_id}?since={cursor - 1}").json()
    assert set(last["nodes"]) == {"out"}
    assert last["nodes"]["out"]["status"] == STATUS_DONE


def test_list_runs(client, monkeypatch):
    """로그 목록(GET /api/runs): 실행한 run이 요약으로 보이고, pipeline_id 필터가 동작한다."""
    c, pipeline_id = client
    monkeypatch.setattr("app.runs._MODEL_OVERRIDE", TestModel())

    assert c.get("/api/runs").json() == []           # 실행 전엔 이력이 비어 있다

    run_id = c.post(
        "/api/runs/start", json={"pipeline_id": pipeline_id, "inputs": {"q1": "작년쯤"}}
    ).json()["run_id"]
    _poll(c, run_id, lambda b: b["status"] == STATUS_DONE)

    rows = c.get("/api/runs").json()
    assert len(rows) == 1
    row = rows[0]
    assert row["id"] == run_id
    assert row["pipeline_id"] == pipeline_id
    assert row["pipeline_name"] == "t"               # 픽스처가 만든 파이프라인 이름(join 확인)
    assert row["status"] == STATUS_DONE
    assert row["total_tokens"] > 0
    assert row["finished_at"] is not None

    # pipeline_id 필터: 일치하면 1건, 없는 id면 0건.
    assert len(c.get(f"/api/runs?pipeline_id={pipeline_id}").json()) == 1
    assert c.get("/api/runs?pipeline_id=999999").json() == []


def test_list_runs_includes_soft_deleted_pipeline(client, monkeypatch):
    """soft-deleted 파이프라인의 실행도 목록에 남는다 — list_runs는 deleted_at 필터를 '일부러' 안 건다.

    (list_pipelines는 deleted_at IS NULL만 보지만 실행 이력은 보존이 목적이라 다르게 둔 의도적
    비대칭이다. 나중에 '일관성' 리팩터로 deleted_at 필터를 list_runs에 더하면 이 테스트가 잡는다.)
    """
    c, pipeline_id = client
    monkeypatch.setattr("app.runs._MODEL_OVERRIDE", TestModel())

    # 활성 상태에서 실행을 1건 만들어 끝까지 돌린다(soft-deleted면 start가 404라 먼저 실행).
    run_id = c.post(
        "/api/runs/start", json={"pipeline_id": pipeline_id, "inputs": {"q1": "작년쯤"}}
    ).json()["run_id"]
    _poll(c, run_id, lambda b: b["status"] == STATUS_DONE)

    # 실제 DELETE 엔드포인트로 소프트 삭제(이력 FK 보존). soft delete 코드 경로까지 함께 검증.
    assert c.delete(f"/api/pipelines/{pipeline_id}").status_code == 204

    # 삭제 후에도 그 실행은 목록에 남고, join도 깨지지 않아 pipeline_name이 유지된다.
    rows = c.get("/api/runs").json()
    assert [r["id"] for r in rows] == [run_id]
    assert rows[0]["pipeline_name"] == "t"


def test_list_runs_orders_newest_first(client, monkeypatch):
    """목록은 최신순(created_at desc) — run을 2개 만들어 나중 실행이 맨 앞에 오는지 검증.

    (run 1개만으론 정렬을 검증할 수 없다: order_by를 지우거나 asc로 뒤집어도 통과해버린다.)
    """
    c, pipeline_id = client
    monkeypatch.setattr("app.runs._MODEL_OVERRIDE", TestModel())

    first = c.post(
        "/api/runs/start", json={"pipeline_id": pipeline_id, "inputs": {"q1": "처음"}}
    ).json()["run_id"]
    _poll(c, first, lambda b: b["status"] == STATUS_DONE)
    # 첫 실행을 끝까지 돌린 뒤 두 번째를 시작 → created_at이 확실히 더 늦다(타이브레이크 불필요).
    second = c.post(
        "/api/runs/start", json={"pipeline_id": pipeline_id, "inputs": {"q1": "나중"}}
    ).json()["run_id"]
    _poll(c, second, lambda b: b["status"] == STATUS_DONE)

    rows = c.get("/api/runs").json()
    assert [r["id"] for r in rows] == [second, first]   # 최신(second)이 맨 앞


def test_cancel(client, monkeypatch):
    """취소: 실행 중 cancel → run이 멈추고 status=error로 마감된다."""
    c, pipeline_id = client
    monkeypatch.setattr("app.runs._MODEL_OVERRIDE", _sleeping_model(5))

    run_id = c.post(
        "/api/runs/start", json={"pipeline_id": pipeline_id, "inputs": {"q1": "작년쯤"}}
    ).json()["run_id"]

    # Agent 노드가 실행(sleep)에 들어갈 때까지 기다렸다가 취소.
    _poll(c, run_id, lambda b: b["nodes"].get("ag", {}).get("status") == STATUS_RUNNING)
    assert c.post(f"/api/runs/{run_id}/cancel").json() == {"cancelled": True}

    body = _poll(c, run_id, lambda b: b["status"] == STATUS_ERROR)
    assert body["status"] == STATUS_ERROR
    assert body["error"] == "실행이 취소되었습니다."
    assert body["nodes"]["ag"]["status"] == STATUS_ERROR  # 취소된 노드도 error(running 잔류 X)


def test_timeout(client, monkeypatch):
    """타임아웃: 제한 시간보다 오래 걸리는 호출 → status=error로 중단된다."""
    c, pipeline_id = client
    monkeypatch.setattr("app.runs.RUN_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr("app.runs._MODEL_OVERRIDE", _sleeping_model(5))

    run_id = c.post(
        "/api/runs/start", json={"pipeline_id": pipeline_id, "inputs": {"q1": "작년쯤"}}
    ).json()["run_id"]

    body = _poll(c, run_id, lambda b: b["status"] == STATUS_ERROR)
    assert body["status"] == STATUS_ERROR
    assert "제한 시간" in body["error"]                   # 친절한 타임아웃 메시지
    assert body["final_result"]["failed_node"] == "ag"   # 어디서 멈췄는지 부분결과 보존


def test_404(client):
    """없는 pipeline으로 start, 없는 run으로 폴링하면 404."""
    c, _ = client
    assert c.post("/api/runs/start", json={"pipeline_id": 999999, "inputs": {}}).status_code == 404
    assert c.get("/api/runs/999999").status_code == 404


def test_invalid_type_rejected(client):
    """입력계약(Phase 1): 글(paragraph) 필드 q1에 숫자를 보내면 실행 전 422로 거부된다."""
    c, pipeline_id = client
    r = c.post("/api/runs/start", json={"pipeline_id": pipeline_id, "inputs": {"q1": 123}})
    assert r.status_code == 422


def test_missing_required_rejected(client):
    """입력계약(Phase 1): required 필드 q1을 안 보내면 422(보낸 값만 검사 — sampleInputs로 안 채움)."""
    c, pipeline_id = client
    r = c.post("/api/runs/start", json={"pipeline_id": pipeline_id, "inputs": {}})
    assert r.status_code == 422


def test_null_graph_rejected_as_422(client):
    """graph 컬럼이 NULL(=빈 그래프)인 파이프라인은 404도, 200+비동기실패도 아니라,
    Run을 만들기 전에 동기 422로 거부된다(구조계약 게이트, #4)."""
    import app.runs
    from sqlmodel import Session

    from app.models import Pipeline

    c, _ = client
    with Session(app.runs.engine) as s:                 # 픽스처가 패치한 테스트 엔진
        p = Pipeline(name="nullg", graph=None)
        s.add(p)
        s.commit()
        s.refresh(p)
        pid = p.id

    r = c.post("/api/runs/start", json={"pipeline_id": pid, "inputs": {}})
    assert r.status_code == 422                          # 빈 그래프는 Run 만들기 전 거부(404 아님)


def test_structurally_invalid_graph_rejected_at_start(client):
    """구조가 잘못된 그래프(예: Output 노드 없음)는 실행 전 동기 422로 거부되고 유령 Run이 안 생긴다."""
    import app.runs
    from sqlmodel import Session, select

    from app.models import Pipeline, Run

    c, _ = client
    bad_graph = {                                        # Output 노드가 없음 → validate_graph가 거부
        "nodes": [
            {"id": "in", "type": "input", "data": {"label": "질문지", "inputSchema": []}},
            {"id": "ag", "type": "agent", "data": {"label": "A", "model": "anthropic:claude-haiku-4-5"}},
        ],
        "edges": [{"id": "e1", "source": "in", "target": "ag"}],
    }
    with Session(app.runs.engine) as s:
        p = Pipeline(name="noout", graph=bad_graph)
        s.add(p)
        s.commit()
        s.refresh(p)
        pid = p.id

    r = c.post("/api/runs/start", json={"pipeline_id": pid, "inputs": {}})
    assert r.status_code == 422
    assert "Output" in r.json()["detail"]               # 사람이 읽을 한국어 이유가 그대로 전달됨

    with Session(app.runs.engine) as s:                 # 유령 Run이 안 생겼는지 확인
        assert s.exec(select(Run).where(Run.pipeline_id == pid)).all() == []


def test_env_timeout_fallbacks(monkeypatch):
    """RUN_TIMEOUT_SECONDS 파싱: 정상값은 그대로, 빈값/0/음수/문자는 기본 120으로 폴백."""
    from app.runs import _env_timeout

    for raw, expected in {"30": 30.0, "0": 120.0, "-5": 120.0, "abc": 120.0, "": 120.0}.items():
        monkeypatch.setenv("RUN_TIMEOUT_SECONDS", raw)
        assert _env_timeout() == expected
    monkeypatch.delenv("RUN_TIMEOUT_SECONDS", raising=False)
    assert _env_timeout() == 120.0  # 미설정 → 기본


def test_get_run_tolerates_legacy_event_without_status(client):
    """구버전 error 이벤트(status 없는 {'message':...}) 행도 500 없이 error로 읽힌다(#1)."""
    import app.runs
    from sqlmodel import Session

    from app.models import EVENT_ERROR, LogEvent, Run

    c, pipeline_id = client
    with Session(app.runs.engine) as s:                 # 픽스처가 패치한 테스트 엔진
        run = Run(pipeline_id=pipeline_id, inputs={})
        s.add(run)
        s.commit()
        s.refresh(run)
        s.add(LogEvent(run_id=run.id, seq=0, node_id="ag", event=EVENT_ERROR, data={"message": "boom"}))
        s.commit()
        run_id = run.id

    body = c.get(f"/api/runs/{run_id}").json()
    assert body["nodes"]["ag"]["status"] == STATUS_ERROR  # event로 status 보정 → 500 안 남
