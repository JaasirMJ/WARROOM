import threading

import pytest
from pydantic import TypeAdapter

from app import pipeline, service
from app.schemas import AnalyzeRequest, LockBuilderLog, RunOverrideRequest
from tests.samples import army_valid, base_clear, det, png_bytes

OV = TypeAdapter(RunOverrideRequest)


def done_run(**kw):
    scan = service.battle_scout([png_bytes()])
    req = AnalyzeRequest(base_map=kw.pop("base", scan.base_map), army=army_valid(), scan_id=scan.scan_id, **kw)
    run_id = service.battle_analyze(req).run_id
    service.wait(run_id)
    return run_id, scan


def override(run_id, body):
    r = service.run_override(run_id, OV.validate_python(body))
    service.wait(run_id)
    return r, service.run_status(run_id)


# ---------------------------------------------------------------- provenance
def test_pv01_unchanged_detections_keep_provenance():
    run_id, scan = done_run()
    base = service.state.get_run(run_id).base
    assert all(d.source == "simulated" and d.status != "confirmed" for d in base.detections)


def test_pv02_changed_detection_becomes_manual():
    # Spec: UC-B2, E-02 (the analyzed base uses the corrected marker as manual/confirmed)
    scan = service.battle_scout([png_bytes()])
    edited = scan.base_map.model_copy(deep=True)
    edited.detections[2].x = 0.11              # moved
    edited.detections[2].source = "screenshot"  # client tries to relabel
    edited.detections[2].confidence = 0.3
    run_id = service.battle_analyze(AnalyzeRequest(base_map=edited, army=army_valid(), scan_id=scan.scan_id)).run_id
    service.wait(run_id)
    d = service.state.get_run(run_id).base.detections[2]
    assert (d.source, d.status, d.confidence) == ("manual", "confirmed", 1.0)
    assert service.state.get_run(run_id).base.detections[0].source == "simulated"


def test_pv03_no_scan_all_manual():
    run_id = service.battle_analyze(AnalyzeRequest(base_map=base_clear(), army=army_valid())).run_id
    service.wait(run_id)
    base = service.state.get_run(run_id).base
    assert base.scout_mode == "manual" and all(d.source == "manual" and d.status == "confirmed" for d in base.detections)


def test_pv04_unknown_scan_404():
    with pytest.raises(service.ApiError) as e:
        service.battle_analyze(AnalyzeRequest(base_map=base_clear(), army=army_valid(), scan_id="gone"))
    assert e.value.status == 404 and "upload the image again" in e.value.message


def test_pv05_o04_edit_detection_forced_manual_and_rerun():
    run_id, _ = done_run()
    body = {"action": "edit_detection", "detail": {
        "detection": det("new_1", "x_bow", 0.2, 0.2, conf=0.4, status="estimated", source="screenshot"),
        "rerun": True}}
    _, st = override(run_id, body)
    d = [x for x in service.state.get_run(run_id).base.detections if x.id == "new_1"][0]
    assert (d.source, d.status) == ("manual", "confirmed") and st.state == "done"
    rec = service.list_overrides(run_id)[-1]
    assert rec.detail["detection"]["source"] == "manual"


def test_o08_delete_detection():
    run_id, _ = done_run()
    _, st = override(run_id, {"action": "edit_detection", "detail": {"delete_id": "scattershot_1"}})
    assert "scattershot_1" not in [d.id for d in service.state.get_run(run_id).base.detections]


# ---------------------------------------------------------------- overrides
def test_o01_reject_plan_new_plan_logged():
    # Spec: UC-B9
    run_id, _ = done_run()
    _, st = override(run_id, {"action": "reject_plan", "detail": {"reason": "Prefer a north entry"}})
    assert st.state == "done" and st.report.plan is not None
    rec = service.list_overrides(run_id)
    assert rec[-1].action == "reject_plan" and rec[-1].detail["reason"] == "Prefer a north entry"
    assert ("override", "info") in [(e.agent, e.status) for e in service.run_events(run_id)]


def test_o02_edit_army_invalid():
    run_id, _ = done_run()
    bad = army_valid(army_capacity=1).model_dump()
    _, st = override(run_id, {"action": "edit_army", "detail": {"army": bad}})
    assert st.report.status == "rejected" and st.report.plan is None and st.report.risks


def test_o03_rerun_critic_plan_unchanged():
    run_id, _ = done_run()
    before = service.run_status(run_id).report.plan
    calls_before = service.run_cost(run_id).calls
    _, st = override(run_id, {"action": "rerun_critic"})
    assert st.report.plan == before
    assert service.run_cost(run_id).calls == calls_before + 1    # UC-B11: cost updates


def test_o05_every_override_logged():
    run_id, _ = done_run()
    override(run_id, {"action": "rerun_critic"})
    override(run_id, {"action": "reject_plan", "detail": {"reason": "x"}})
    recs = service.list_overrides(run_id)
    assert [r.action for r in recs] == ["rerun_critic", "reject_plan"]
    assert all(r.run_id == run_id and r.ts > 0 for r in recs)


def test_o06_unknown_run():
    with pytest.raises(service.ApiError) as e:
        service.run_override("nope", OV.validate_python({"action": "rerun_critic"}))
    assert e.value.status == 404


def test_o07_lock_builder_log():
    service.log_override(LockBuilderLog(action="lock_builder", detail={"builder": "B1", "locked": True}))
    recs = service.list_overrides()
    assert recs[-1].action == "lock_builder" and recs[-1].run_id is None


def test_o10_running_and_no_plan_409(monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(pipeline, "run_battle", lambda ctx: gate.wait(5) and None)
    run_id = service.battle_analyze(AnalyzeRequest(base_map=base_clear(), army=army_valid())).run_id
    with pytest.raises(service.ApiError) as e:
        service.run_override(run_id, OV.validate_python({"action": "rerun_critic"}))
    assert e.value.status == 409
    gate.set()
    service.wait(run_id)
    with pytest.raises(service.ApiError) as e2:   # finished but never produced a plan
        service.run_override(run_id, OV.validate_python({"action": "rerun_critic"}))
    assert e2.value.status == 409


def test_co04_e07_budget_override(monkeypatch):
    # Spec: UC-B13
    monkeypatch.setenv("MAX_LLM_CALLS_PER_RUN", "4")   # scout, tactician, critic, tactician; 2nd critic blocked
    run_id, _ = done_run()
    st = service.run_status(run_id)
    assert st.report.status == "budget_exceeded"
    spent = st.report.cost.calls
    _, st2 = override(run_id, {"action": "budget_override"})
    assert st2.report.status == "approved" and st2.report.cost.calls > spent
    assert st2.report.cost.budget_usd == 1.0
    assert service.list_overrides(run_id)[-1].action == "budget_override"
