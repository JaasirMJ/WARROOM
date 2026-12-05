"""The judges' demo (D-43) runs end to end on the shipped game data, through the normal service calls."""
from pydantic import TypeAdapter

from app import config, demo_kit, service, service_rules
from app.schemas import (AnalyzeRequest, ArmyInput, LiveStateRequest, RunOverrideRequest, VillageInput,
                         WarScoreRequest)


def _shipped_data(monkeypatch):
    monkeypatch.setenv("GAME_DATA_DIR", str(config.REPO_ROOT / "backend" / "game_data"))
    monkeypatch.setenv("GAME_CONSTANTS_PATH", str(config.REPO_ROOT / "config" / "game_constants.json"))


def _done(run_id):
    service.wait(run_id, timeout=60)
    st = service.run_status(run_id)
    assert st.state == "done", st.error
    return st.report


def test_demo_base_png_is_a_labelled_illustration():
    png = demo_kit.base_png()
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 10_000
    from PIL import Image
    import io
    assert Image.open(io.BytesIO(png)).size == (demo_kit.W, demo_kit.H)


def test_demo_runs_every_stage_end_to_end(monkeypatch):
    _shipped_data(monkeypatch)
    k = demo_kit.kit()
    # 1-2 scan the demo base (normal Scout path; scan details logged, image kept in memory only)
    scan = service.battle_scout([demo_kit.base_png()])
    assert len(scan.base_map.detections) == 7 and service.scan_history()[0].scan_id == scan.scan_id
    # 3-5 agents plan, verify and critique
    army = ArmyInput.model_validate(k["army"])
    run_id = service.battle_analyze(AnalyzeRequest(scan_id=scan.scan_id, base_map=scan.base_map, army=army,
                                                   mode=k["mode"])).run_id
    r = _done(run_id)
    assert r.status == "approved" and r.plan is not None and r.verifier and not r.verifier.failures
    assert any(e.agent == "critic" and e.status == "revision_requested" for e in service.run_events(run_id))
    # 6 human override: reject the plan -> new plan, logged (the budget may stop it: that is the guardrail)
    service.run_override(run_id, TypeAdapter(RunOverrideRequest).validate_python(
        {"action": "reject_plan", "detail": {"reason": "Demo: try another entry"}}))
    r2 = _done(run_id)
    if r2.status == "budget_exceeded":
        service.run_override(run_id, TypeAdapter(RunOverrideRequest).validate_python({"action": "budget_override"}))
        r2 = _done(run_id)
    assert r2.status == "approved"
    assert any(o.action == "reject_plan" for o in service.list_overrides(run_id))
    # 7 live raid calls for three moments of the attack
    calls = [service_rules.run_live_call(run_id, LiveStateRequest.model_validate(s)) for s in k["live_states"]]
    assert all(c.calls for c in calls)
    # 8 village plan, 9 war score
    v = service.village_plan(VillageInput.model_validate(k["village"]))
    assert v.review.approved and v.plan.schedule
    w = service_rules.war_score(WarScoreRequest.model_validate(k["war"]))
    assert w.stars == {"us": 5, "them": 3} and w.winner == "us"
    # 10 dashboard: the run is in history
    assert service_rules.history()[0].run_id == run_id
