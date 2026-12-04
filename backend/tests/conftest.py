import os
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
os.environ["LLM_PROVIDER"] = "mock"


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Mock provider, temp DATA_DIR, fixture game data (unverified by default), clean state."""
    for var in ("LLM_API_KEY", "LLM_MODEL", "SCOUT_MODE", "COST_PER_MTOK_IN", "COST_PER_MTOK_OUT",
                "MAX_RUN_BUDGET_USD", "MAX_LLM_CALLS_PER_RUN", "MAX_UPLOAD_MB", "MAX_IMAGE_PIXELS",
                "MAX_CONCURRENT_RUNS", "MAX_STORED_SCANS"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("GAME_DATA_DIR", str(FIXTURES / "gd_false"))
    monkeypatch.setenv("GAME_CONSTANTS_PATH", str(FIXTURES / "constants_false.json"))
    from app import events, llm, service, state
    state.reset()
    events.reset()
    service.reset()
    llm._client = None
    yield
    service.reset()


@pytest.fixture
def verified_gamedata(monkeypatch):
    monkeypatch.setenv("GAME_DATA_DIR", str(FIXTURES / "gd_true"))
    monkeypatch.setenv("GAME_CONSTANTS_PATH", str(FIXTURES / "constants_true.json"))
