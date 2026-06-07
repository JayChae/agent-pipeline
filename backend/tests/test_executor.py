"""A3 end-to-end 검증 — 하드코딩 graph(Input→Agent→Output)를 실행(§7·§12).

API 키 없이 TestModel을 `execute(..., model_override=...)`로 주입한다(executor가 agent를
내부 생성하므로 인스턴스 .override는 불가 → 공식 검증된 agent.run(model=...) 경로).
- 테스트①: 인메모리 emit으로 execute 로직 검증(DB 무관 = seam 순수성).
- 테스트②: 임시 DB + runlog.make_emit으로 LogEvent 행·Run 합계 적재 검증.
"""

import asyncio

from pydantic_ai.models.test import TestModel
from sqlmodel import Session, SQLModel, select

from app.db import make_engine
from app.executor import execute
from app.models import (
    EVENT_DONE,
    EVENT_NODE_STATUS,
    STATUS_RUNNING,
    LogEvent,
    Pipeline,
    Run,
)
from app.sample_graph import SAMPLE_GRAPH as GRAPH  # 그래프 모양은 한곳(sample_graph)에서 공유(중복 제거)
from app.sample_graph import SAMPLE_INPUTS as INPUTS


def test_execute_end_to_end_in_memory_emit():
    """인메모리 emit: 반환값·running→done·done 지표 키를 검증(DB 없이)."""
    events = []

    async def emit(node_id, event, data):
        events.append((node_id, event, data))

    final_result = asyncio.run(
        execute(GRAPH, INPUTS, emit, model_override=TestModel())
    )

    # Output은 상류 Agent 출력을 label 키로 집계 → {"재질문생성": <텍스트>}.
    assert "재질문생성" in final_result
    assert isinstance(final_result["재질문생성"], str)   # 출력은 항상 순수 텍스트(단순화 v3)

    # 노드 시작에 running 행이 있고, 실행 당시의 표시 이름(label)이 함께 박제된다(로그 상세가 UUID 대신 보여줌).
    assert ("ag", EVENT_NODE_STATUS, {"label": "재질문생성", "status": STATUS_RUNNING}) in events
    # Input 노드는 data.label이 없어 타입 기본값("입력")으로 박제된다(NODE_TYPE_LABELS 폴백).
    assert ("in", EVENT_NODE_STATUS, {"label": "입력", "status": STATUS_RUNNING}) in events

    # Agent 종료 done 행의 data에 요약지표 5종이 모두 있다(§5 검증 기준).
    done = next(d for (nid, ev, d) in events if nid == "ag" and ev == EVENT_DONE)
    assert set(done) >= {"output", "tokens", "cost", "duration_ms", "attempts"}
    assert isinstance(done["cost"], float)
    assert done["tokens"] > 0  # TestModel도 usage 추정치를 채워줌
    # 도구를 안 켠 Agent는 done에 tool_calls 키가 아예 없다(하위호환 — 기존 페이로드와 동일).
    assert "tool_calls" not in done


def test_execute_emits_tool_calls_when_agent_has_tools():
    """도구를 켠 Agent는 done.data.tool_calls에 호출 내역(이름·인자·반환)이 실린다(§4).

    TestModel은 붙은 도구를 자동 호출하므로(conftest가 DEMO_DELAY_SECONDS=0), 두 데모 툴이
    모두 호출돼 {name, args(dict), result(str)} 형태로 잡힌다.
    """
    import copy

    graph = copy.deepcopy(GRAPH)  # 공유 SAMPLE_GRAPH를 더럽히지 않게 사본에 도구를 켠다
    agent_node = next(n for n in graph["nodes"] if n["id"] == "ag")
    agent_node["data"]["tools"] = ["download_file", "register_followup"]

    events = []

    async def emit(node_id, event, data):
        events.append((node_id, event, data))

    asyncio.run(execute(graph, INPUTS, emit, model_override=TestModel()))

    done = next(d for (nid, ev, d) in events if nid == "ag" and ev == EVENT_DONE)
    tool_calls = done["tool_calls"]
    assert {tc["name"] for tc in tool_calls} == {"download_file", "register_followup"}
    assert all(isinstance(tc["args"], dict) for tc in tool_calls)
    assert all(isinstance(tc["result"], str) for tc in tool_calls)


def test_execute_writes_logevents_and_run_totals(tmp_path, monkeypatch):
    """임시 DB + make_emit: LogEvent에 running→done 행이 쌓이고 Run 합계가 적재된다."""
    # runlog가 쓰는 engine을 임시 파일 DB로 교체(dev.db 오염 방지).
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr("app.runlog.engine", engine)

    # Pipeline·Run 1행 준비(FK 충족).
    with Session(engine) as s:
        pipe = Pipeline(name="t", graph=GRAPH)
        s.add(pipe)
        s.commit()
        s.refresh(pipe)
        run = Run(pipeline_id=pipe.id, inputs=INPUTS)
        s.add(run)
        s.commit()
        s.refresh(run)
        run_id = run.id

    from app.runlog import make_emit  # engine 패치 후 import

    asyncio.run(execute(GRAPH, INPUTS, make_emit(run_id), model_override=TestModel()))

    with Session(engine) as s:
        logs = s.exec(select(LogEvent).where(LogEvent.run_id == run_id).order_by(LogEvent.seq)).all()
        events = [(lg.node_id, lg.event) for lg in logs]
        # Agent 노드의 running 행과 done 행이 모두 있다.
        assert ("ag", EVENT_NODE_STATUS) in events  # running
        assert ("ag", EVENT_DONE) in events

        run = s.get(Run, run_id)
        assert run.total_tokens > 0  # done 이벤트에서 누적됨
        assert run.total_cost >= 0.0
