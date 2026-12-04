import threading

import pytest

from app import llm, pipeline, service
from app.schemas import AnalyzeRequest, BaseMap
from tests.samples import army_valid, base_clear, base_empty, png_bytes


def analyze(base=None, army=None, scan_id=None, **kw):
    req = AnalyzeRequest(base_map=base or base_clear(), army=army or army_valid(), scan_id=scan_id, **kw)
    run_id = service.battle_analyze(req).run_id
    service.wait(run_id)
    return run_id, service.run_status(run_id)


def agents_of(run_id):
    return [(e.agent, e.status) for e in service.run_events(run_id)]


def test_p09_e01_mock_default_run_one_revision_provisional():
    # Spec: P-02 (Critic rejects once, then approves), UC-B6
    scan = service.battle_scout([png_bytes()])
    run_id, st = analyze(base=scan.base_map, scan_id=scan.scan_id)
    r = st.report
    assert st.state == "done" and r.status == "approved"
    evs = agents_of(run_id)
    assert evs.count(("critic", "revision_requested")) == 1
    assert sum(1 for a, _ in evs if a == "tactician") == 2
    assert r.plan.summary.startswith("Revised")
    assert "provisional: unverified game data" in r.labels and r.validation_provisional
    # CO-08: scout call included; 1 scout + 2 tactician + 2 critic
    assert r.cost.includes_scout and r.cost.calls == 5


def test_p01_first_plan_approved_event_order(monkeypatch):
    def fake(kind, system, user, tracker, tool_schema, mock_context=None, **kw):
        tracker.add(0, 0)
        from app import mock_data
        ctx = dict(mock_context or {})
        if kind == "tactician":
            ctx["feedback"] = ["force complete"]
        return mock_data.get(kind, ctx)
    monkeypatch.setattr(llm, "complete_json", fake)
    run_id, st = analyze()
    assert st.report.status == "approved"
    order = [a for a, _ in agents_of(run_id)]
    assert order == ["intake", "validator", "tactician", "verifier", "critic", "reviewer"]


def test_p03_ue_b7_critic_always_rejects(monkeypatch):
    def fake(kind, system, user, tracker, tool_schema, mock_context=None, **kw):
        tracker.add(0, 0)
        from app import mock_data
        if kind == "critic":
            return {"approved": False, "issues": ["weak funnel"], "required_changes": ["fix funnel"]}
        return mock_data.get(kind, mock_context)
    monkeypatch.setattr(llm, "complete_json", fake)
    run_id, st = analyze()
    assert st.report.status == "rejected" and st.report.plan is not None
    assert sum(1 for a, _ in agents_of(run_id) if a == "tactician") == 3
    assert any("weak funnel" in r for r in st.report.risks)


def test_p04_e03_invalid_army_no_tactician():
    run_id, st = analyze(army=army_valid(army_capacity=1))
    assert st.report.status == "rejected" and st.report.plan is None
    assert "tactician" not in [a for a, _ in agents_of(run_id)]


def test_p05_p11_plan_vs_army_fails_every_attempt(monkeypatch):
    calls = []

    def fake(kind, system, user, tracker, tool_schema, mock_context=None, **kw):
        tracker.add(0, 0)
        calls.append(kind)
        from app import mock_data
        d = mock_data.get(kind, mock_context)
        if kind == "tactician":
            d["troops_used"] = {"alpha": 999}
        return d
    monkeypatch.setattr(llm, "complete_json", fake)
    run_id, st = analyze()
    assert "critic" not in calls and calls.count("tactician") == 3
    assert st.report.status == "rejected"
    assert any("999" in r for r in st.report.risks)


def test_p06_p07_needs_info():
    _, st = analyze(base=base_empty())
    assert st.report.status == "needs_info" and st.report.missing_info
    _, st2 = analyze(base=BaseMap(image_ok=True, detections=[]))
    assert st2.report.status == "needs_info"


def test_p08_llm_raises_clean_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret internal detail")
    monkeypatch.setattr(llm, "complete_json", boom)
    _, st = analyze()
    assert st.state == "error" and "secret internal detail" not in (st.error or "")
    assert "Traceback" not in (st.error or "")


def test_p10_event_fields():
    run_id, _ = analyze()
    for e in service.run_events(run_id):
        assert e.agent and e.status and e.summary and e.ts > 0


def test_p12_too_many_runs(monkeypatch):
    monkeypatch.setenv("MAX_CONCURRENT_RUNS", "1")
    gate = threading.Event()
    monkeypatch.setattr(pipeline, "run_battle", lambda ctx: gate.wait(5) and None)
    service.battle_analyze(AnalyzeRequest(base_map=base_clear(), army=army_valid()))
    with pytest.raises(service.ApiError) as e:
        service.battle_analyze(AnalyzeRequest(base_map=base_clear(), army=army_valid()))
    assert e.value.status == 429
    gate.set()


def test_p13_shutdown_marks_running_error(monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(pipeline, "run_battle", lambda ctx: gate.wait(5) and None)
    run_id = service.battle_analyze(AnalyzeRequest(base_map=base_clear(), army=army_valid())).run_id
    service.shutdown_executor()
    gate.set()
    st = service.run_status(run_id)
    assert st.state == "error" and st.error == service.SHUTDOWN_MSG


def test_co02_call_cap_stops_before_third(monkeypatch):
    monkeypatch.setenv("MAX_LLM_CALLS_PER_RUN", "2")
    _, st = analyze()
    assert st.report.status == "budget_exceeded" and st.report.cost.calls == 2


def test_co05_cost_in_every_report():
    for base, army in ((base_clear(), army_valid()), (base_empty(), army_valid()),
                       (base_clear(), army_valid(army_capacity=1))):
        _, st = analyze(base=base, army=army)
        assert st.report.cost is not None


def test_co06_budget_hit_during_reviewer_uses_template(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "m")
    from app import mock_data
    from app.cost import BudgetExceeded

    def fake(kind, system, user, tracker, tool_schema, mock_context=None, **kw):
        if kind == "explain":
            raise BudgetExceeded(tracker.summary(), "cap")
        tracker.add(0, 0)
        return mock_data.get(kind, mock_context)
    monkeypatch.setattr(llm, "complete_json", fake)
    _, st = analyze()
    assert st.state == "done" and st.report.explanation


def test_ur_rules_from_request_applied():
    from app.schemas import UserRule
    _, st = analyze(rules=[UserRule(id="no_alpha", kind="never_use_troop", troop="alpha")])
    assert st.report.status == "rejected" and st.report.rule_violations[0].rule_id == "no_alpha"


def test_a06_unknown_run_404():
    with pytest.raises(service.ApiError) as e:
        service.run_status("missing")
    assert e.value.status == 404
