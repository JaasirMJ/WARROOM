import os
import tempfile

import pytest

from app import llm, service
from app.agents import advisor
from app.schemas import AnalyzeRequest, ArmySuggestion, RawAdvice, StrategyOption
from tests.samples import army_valid, base_clear, png_bytes

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")


def make_video(frames=30, fps=10, w=320, h=240, sharp_at=None, codec="mp4v", suffix=".mp4"):
    """Synthetic video: flat frames with a gradient; one frame gets a sharp checkerboard."""
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*codec), fps, (w, h))
    for i in range(frames):
        f = np.full((h, w, 3), (i * 7) % 255, np.uint8)
        f[:, : (i * 9) % w] = 40                         # changes the dHash between samples
        if sharp_at is not None and i == sharp_at:
            f = np.kron((np.indices((h // 8, w // 8)).sum(axis=0) % 2) * 255,
                        np.ones((8, 8))).astype(np.uint8)
            f = np.stack([f] * 3, axis=-1)
        vw.write(f)
    vw.release()
    data = open(path, "rb").read()
    os.unlink(path)
    return data


def test_video_scout_picks_sharpest_frame_and_stores_scan():
    data = make_video(frames=40, fps=10, sharp_at=20)
    r = service.battle_scout_video([data])
    assert r.frame_t_s == pytest.approx(2.0, abs=0.01)
    assert r.frames_sampled == 4 and r.frames_distinct >= 2
    assert r.cost.calls == 1 and r.cost.includes_scout          # one frame -> one Scout call
    assert any("video frame at 2.0s" in a for a in r.base_map.assumptions)
    assert all(d.source == "simulated" for d in r.base_map.detections)
    assert service.scan_image(r.scan_id).startswith(b"\x89PNG")
    # the scan works with analyze exactly like a screenshot scan
    run_id = service.battle_analyze(AnalyzeRequest(scan_id=r.scan_id, base_map=r.base_map, army=army_valid())).run_id
    service.wait(run_id)
    assert service.run_status(run_id).report.cost.includes_scout


def test_video_rejects_non_video_and_image():
    for data in (b"hello world, not a video at all", png_bytes()):
        with pytest.raises(service.ApiError) as e:
            service.battle_scout_video([data])
        assert e.value.status == 415


def test_video_corrupt_container_422():
    with pytest.raises(service.ApiError) as e:
        service.battle_scout_video([b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 200])
    assert e.value.status == 422


def test_video_too_long(monkeypatch):
    monkeypatch.setenv("MAX_VIDEO_SECONDS", "2")
    with pytest.raises(service.ApiError) as e:
        service.battle_scout_video([make_video(frames=40, fps=10)])
    assert e.value.status == 413 and "too long" in e.value.message


def test_video_size_limit(monkeypatch):
    monkeypatch.setenv("MAX_VIDEO_MB", "1")
    with pytest.raises(service.ApiError) as e:
        service.battle_scout_video(iter([b"\x00" * (1024 * 1024)] * 3))
    assert e.value.status == 413


def test_video_needs_llm(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    with pytest.raises(service.ApiError) as e:
        service.battle_scout_video([make_video()])
    assert e.value.status == 503


# ---------------------------------------------------------------- advisor
def done_run(army=None):
    run_id = service.battle_analyze(AnalyzeRequest(base_map=base_clear(), army=army or army_valid())).run_id
    service.wait(run_id)
    return run_id


def test_advisor_mock_end_to_end():
    run_id = done_run()
    rep = service.run_advise(run_id)
    assert rep.strategies and rep.alternative_armies
    assert all(s.valid for s in rep.strategies), [s.errors for s in rep.strategies]
    assert all(a.valid for a in rep.alternative_armies), [a.errors for a in rep.alternative_armies]
    # alternative armies fit the same capacity and use only troops unlocked at TH10 in fixture data
    for a in rep.alternative_armies:
        assert a.housing_used <= 40 and set(a.troops) <= {"alpha", "bravo", "charlie"}   # all unlocked by TH10
    assert "not simulated" in rep.labels and "provisional: unverified game data" in rep.labels
    assert rep.cost.calls == service.run_cost(run_id).calls
    assert ("advisor", "completed") in [(e.agent, e.status) for e in service.run_events(run_id)]


def test_advisor_checks_reject_bad_suggestions():
    base, army = base_clear(), army_valid()
    raw = RawAdvice(
        strategies=[StrategyOption(name="greedy", summary="x", troops_used={"alpha": 99}, counters=["inferno_tower_1"]),
                    StrategyOption(name="ghost", summary="x", troops_used={"alpha": 1}, counters=["nope_1"]),
                    StrategyOption(name="ok", summary="x", troops_used={"alpha": 5}, counters=["inferno_tower_1", "air_defense_1"])],
        alternative_armies=[
            ArmySuggestion(name="over", troops={"bravo": 9}),                      # 45 > 40
            ArmySuggestion(name="locked", troops={"charlie": 1}),                  # needs TH9 -> fine at TH10; use TH below
            ArmySuggestion(name="unknown", troops={"dragonzilla": 1}),
            ArmySuggestion(name="same", troops=dict(army.troops), spells=dict(army.spells)),
            ArmySuggestion(name="good", troops={"alpha": 40}, counters=["air_defense_1"]),
        ])
    strategies, alts = advisor.check(base, army.model_copy(update={"town_hall": 5}), raw)
    by = {s.name: s for s in strategies}
    assert not by["greedy"].valid and "99" in by["greedy"].errors[0]
    assert not by["ghost"].valid and "nope_1" in by["ghost"].errors[0]
    assert by["ok"].valid and by["ok"].threat_coverage == 2
    assert strategies[0].name == "ok"                                   # valid first, then coverage
    a = {x.name: x for x in alts}
    assert not a["over"].valid and "45" in " ".join(a["over"].errors)
    assert not a["locked"].valid and "Town Hall 9" in " ".join(a["locked"].errors)
    assert not a["unknown"].valid and "not in game data" in " ".join(a["unknown"].errors)
    assert not a["same"].valid and "Same as your current army" in a["same"].errors
    assert a["good"].valid and alts[0].name == "good"


def test_advisor_budget_stop(monkeypatch):
    run_id = done_run()
    monkeypatch.setattr(service.state.get_run(run_id).tracker, "max_calls", service.run_cost(run_id).calls)
    with pytest.raises(service.ApiError) as e:
        service.run_advise(run_id)
    assert e.value.status == 402


def test_advisor_unknown_run_and_running(monkeypatch):
    with pytest.raises(service.ApiError) as e:
        service.run_advise("nope")
    assert e.value.status == 404


def test_advisor_invalid_llm_output_twice(monkeypatch):
    run_id = done_run()

    def bad(kind, system, user, tracker, tool_schema, **kw):
        tracker.add(0, 0)
        return {"strategies": [{"summary": "missing name"}]}
    monkeypatch.setattr(llm, "complete_json", bad)
    with pytest.raises(service.ApiError) as e:
        service.run_advise(run_id)
    assert e.value.status == 502
