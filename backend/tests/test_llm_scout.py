from types import SimpleNamespace

import pytest

from app import llm, service
from app.agents import scout
from app.cost import CostTracker
from app.schemas import RawScoutOutput
from tests.samples import png_bytes


class FakeClient:
    """Mimics anthropic.Anthropic().messages.create; records every call."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        return self.responses.pop(0)


def tool_resp(data, stop="tool_use", tin=100, tout=50, name="submit_scout"):
    return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name=name, input=data)],
                           stop_reason=stop, usage=SimpleNamespace(input_tokens=tin, output_tokens=tout))


def text_resp(text="{}"):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason="end_turn",
                           usage=SimpleNamespace(input_tokens=10, output_tokens=5))


def scout_data(**kw):
    d = {"image_ok": True, "detections": [
        {"id": "th", "type": "town_hall", "x": 0.5, "y": 0.5, "confidence": 0.9, "status": "estimated"}]}
    d.update(kw)
    return d


@pytest.fixture
def anthropic_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL", "test-model")

    def install(responses):
        fake = FakeClient(responses)
        monkeypatch.setattr(llm, "_anthropic_client", lambda s: fake)
        return fake
    return install


def run_scout():
    return scout.run(png_bytes(), "image/png", CostTracker())


def test_s01_tool_use_parsed_forced_tool(anthropic_env):
    fake = anthropic_env([tool_resp(scout_data())])
    base = run_scout()
    assert base.detections[0].source == "screenshot" and base.scout_mode == "llm"
    call = fake.calls[0]
    assert call["tool_choice"] == {"type": "tool", "name": "submit_scout"}
    assert call["tools"][0]["input_schema"] == RawScoutOutput.model_json_schema()
    assert call["messages"][-1]["content"][0]["type"] == "image"


def test_s02_no_tool_block_retry_then_agent_error(anthropic_env):
    fake = anthropic_env([text_resp(), text_resp()])
    with pytest.raises(llm.AgentError):
        run_scout()
    assert len(fake.calls) == 2
    assert "previous output was invalid" in fake.calls[1]["messages"][-1]["content"][-1]["text"]


def test_s02b_retry_succeeds(anthropic_env):
    anthropic_env([text_resp(), tool_resp(scout_data())])
    assert run_scout().detections


def test_s03_out_of_range_coords_retry_then_error(anthropic_env):
    bad = scout_data(detections=[{"id": "a", "type": "town_hall", "x": 1.4, "y": 0.5, "confidence": 0.9}])
    fake = anthropic_env([tool_resp(bad), tool_resp(bad)])
    with pytest.raises(llm.AgentError):
        run_scout()
    assert len(fake.calls) == 2


def test_s15_truncated_is_failure(anthropic_env):
    fake = anthropic_env([tool_resp(scout_data(), stop="max_tokens"), tool_resp(scout_data())])
    assert run_scout().detections and len(fake.calls) == 2


def test_co09_failed_output_tokens_counted(anthropic_env):
    anthropic_env([text_resp(), text_resp()])
    t = CostTracker()
    with pytest.raises(llm.AgentError):
        scout.run(png_bytes(), "image/png", t)
    assert t.calls == 2 and t.input_tokens == 20


def test_s04_s11_traps_and_unknown_types_dropped():
    data = scout_data(detections=[
        {"id": "t", "type": "spring_trap", "x": .1, "y": .1, "confidence": .5},
        {"id": "c", "type": "cannon", "x": .2, "y": .2, "confidence": .5},
        {"id": "a", "type": "air_defense", "x": .3, "y": .3, "confidence": .5}])
    base = scout.parse_scout(data, "anthropic")
    assert [d.type for d in base.detections] == ["air_defense"]


def test_s05_duplicate_ids_renamed():
    data = scout_data(detections=[
        {"id": "x", "type": "air_defense", "x": .3, "y": .3, "confidence": .5},
        {"id": "x", "type": "air_defense", "x": .4, "y": .3, "confidence": .5},
        {"id": "x", "type": "town_hall", "x": .5, "y": .3, "confidence": .5}])
    ids = [d.id for d in scout.parse_scout(data, "anthropic").detections]
    assert len(set(ids)) == 3


def test_s06_zero_detections_image_not_ok():
    base = scout.parse_scout(scout_data(detections=[]), "anthropic")
    assert base.image_ok is False and base.missing_info


def test_s13_mock_scout_simulated():
    base = run_scout()
    assert base.scout_mode == "mock" and len(base.detections) == 7
    assert all(d.source == "simulated" for d in base.detections)
    assert not any(d.status == "confirmed" for d in base.detections)


def test_s14_confirmed_downgraded():
    data = scout_data(detections=[{"id": "a", "type": "town_hall", "x": .5, "y": .5, "confidence": .9,
                                   "status": "confirmed"}])
    base = scout.parse_scout(data, "anthropic")
    assert base.detections[0].status == "estimated" and scout.DOWNGRADE_NOTE in base.assumptions


def test_yolo_mode_falls_back_with_note(monkeypatch):
    # Spec: UC-B19
    monkeypatch.setenv("SCOUT_MODE", "yolo")
    assert scout.YOLO_FALLBACK_NOTE in run_scout().assumptions
    assert service.health().yolo_available is False


def test_a02_scout_endpoint_and_a14_image():
    r = service.battle_scout([png_bytes(80, 40)])
    assert r.scan_id and r.image_width == 80 and r.cost.calls == 1 and r.cost.includes_scout
    img = service.scan_image(r.scan_id)
    assert img.startswith(b"\x89PNG")
    with pytest.raises(service.ApiError) as e:
        service.scan_image("nope")
    assert e.value.status == 404


def test_a03_bad_upload_status():
    with pytest.raises(service.ApiError) as e:
        service.battle_scout([b"MZ\x90\x00 not an image"])
    assert e.value.status == 415


def test_scan_store_eviction(monkeypatch):
    monkeypatch.setenv("MAX_STORED_SCANS", "2")
    ids = [service.battle_scout([png_bytes()]).scan_id for _ in range(3)]
    with pytest.raises(service.ApiError):
        service.scan_image(ids[0])
    assert service.scan_image(ids[2])
