"""테스트 공용 설정(pytest가 자동으로 읽는 파일).

데모 도구(app/tools.py)는 '실제처럼 몇 초 걸리는 척' asyncio.sleep을 한다.
테스트에선 그 지연을 0으로 만들어 빠르게 돌린다 — autouse라 모든 테스트에 자동 적용된다.
"""

import pytest

import app.tools


@pytest.fixture(autouse=True)
def _no_tool_delay(monkeypatch):
    """도구 지연(DEMO_DELAY_SECONDS)을 0으로 — 테스트가 sleep 때문에 느려지지 않게."""
    monkeypatch.setattr(app.tools, "DEMO_DELAY_SECONDS", 0)
