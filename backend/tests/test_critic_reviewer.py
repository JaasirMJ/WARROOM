import pytest

from app import llm
from app.agents import critic, reviewer
from app.cost import CostTracker
from app.schemas import CriticVerdict, RuleViolation, ValidatorResult
from tests.samples import army_valid, base_clear, base_unknown_threat, plan_for

OK = ValidatorResult(passed=True)


def fake_llm(monkeypatch, approved=True, issues=()):
    def fake(kind, system, user, tracker, tool_schema, **kw):
        tracker.add(0, 0)
        if kind == "critic":
            return {"approved": approved, "issues": list(issues), "required_changes": list(issues)}
        return {"text": "explained"}
    monkeypatch.setattr(llm, "complete_json", fake)


def test_cr01_priority_target_only_rejected_even_if_llm_approves(monkeypatch):
    # Spec: SEC-05 (an injected 'approved' verdict cannot override the rule check)
    fake_llm(monkeypatch, approved=True)
    base, army = base_clear(), army_valid()
    plan = plan_for(base, army, respond_to=[])
    assert "air_defense_1" in plan.priority_targets
    v = critic.run(base, army, plan, CostTracker())
    assert not v.approved and set(v.unaddressed_threats) == {"inferno_tower_1", "air_defense_1"}


def test_cr01b_empty_response_or_no_orders():
    base, army = base_clear(), army_valid()
    plan = plan_for(base, army)
    p1 = plan.model_copy(deep=True)
    p1.threat_responses[0].response = "   "
    p2 = plan.model_copy(deep=True)
    p2.threat_responses[0].deployment_orders = []
    assert not critic.rule_check(base, p1).approved
    assert not critic.rule_check(base, p2).approved


def test_cr01c_missing_deployment_order():
    base, army = base_clear(), army_valid()
    plan = plan_for(base, army).model_copy(deep=True)
    plan.threat_responses[0].deployment_orders = [99]
    v = critic.rule_check(base, plan)
    assert not v.approved and "99" in " ".join(v.issues)


def test_cr02_unknown_threat_not_required_reviewer_flags():
    base = base_unknown_threat()
    plan = plan_for(base, army_valid())
    assert critic.rule_check(base, plan).approved
    rep = reviewer.review("r", base, OK, plan, OK, CriticVerdict(approved=True), tracker=CostTracker(), violations=[])
    assert any("unknown type" in r for r in rep.risks)


@pytest.mark.parametrize("update", [
    {"entry": {"point": {"x": .5, "y": .9}, "label": " "}}, {"funnel": ""}, {"funnel_points": []},
    {"deployment": [], "threat_responses": []},
])
def test_cr03_structure(update):
    # Spec: W-PLAN
    base = base_clear()
    data = plan_for(base, army_valid()).model_dump()
    data.update(update)
    from app.schemas import AttackPlan
    assert not critic.rule_check(base, AttackPlan.model_validate(data)).approved


def test_cr04_trap_label():
    # Spec: W-TRAP
    base = base_clear()
    plan = plan_for(base, army_valid()).model_copy(deep=True)
    plan.possible_trap_zones[0].label = "trap here"
    assert any("Trap zone" in i for i in critic.rule_check(base, plan).issues)


def test_cr05_unknown_ids():
    base = base_clear()
    plan = plan_for(base, army_valid()).model_copy(update={"priority_targets": ["ghost_1"]})
    assert any("ghost_1" in i for i in critic.rule_check(base, plan).issues)


def test_cr06_all_pass_llm_approves(monkeypatch):
    fake_llm(monkeypatch, approved=True)
    base, army = base_clear(), army_valid()
    assert critic.run(base, army, plan_for(base, army), CostTracker()).approved


def test_cr07_duplicate_responses():
    base = base_clear()
    plan = plan_for(base, army_valid()).model_copy(deep=True)
    plan.threat_responses.append(plan.threat_responses[0].model_copy())
    assert any("2 threat_responses" in i for i in critic.rule_check(base, plan).issues)


def test_cr08_llm_rejects_generic(monkeypatch):
    fake_llm(monkeypatch, approved=False, issues=["Response for inferno_tower_1 is generic"])
    base, army = base_clear(), army_valid()
    v = critic.run(base, army, plan_for(base, army), CostTracker())
    assert not v.approved and any("generic" in i for i in v.issues)


def _review(army_result=OK, plan_result=OK, verdict=CriticVerdict(approved=True), violations=()):
    base, army = base_clear(), army_valid()
    return reviewer.review("r", base, army_result, plan_for(base, army), plan_result, verdict,
                           tracker=CostTracker(), violations=list(violations))


def test_r01_to_r05():
    bad = ValidatorResult(passed=False, errors=["x"])
    assert _review(army_result=bad).status == "rejected"
    assert _review(plan_result=bad).status == "rejected"
    assert _review(verdict=CriticVerdict(approved=False)).status == "rejected"
    assert _review().status == "approved"
    rep = _review(violations=[RuleViolation(rule_id="r", message="broke rule r")])
    assert rep.status == "rejected" and rep.rule_violations[0].rule_id == "r"


def test_r06_confidence():
    approved = _review()
    unapproved = _review(verdict=CriticVerdict(approved=False))
    # targets: inferno .8, air_defense .7 -> mean .75, estimated x0.8 = .6
    assert approved.confidence == pytest.approx(0.6)
    assert unapproved.confidence == pytest.approx(0.42)
    assert reviewer.compute_confidence(base_clear(), None, None) == 0.0


def test_r07_labels():
    rep = _review()
    assert "recommended" in rep.labels
    assert "guarantee" not in rep.model_dump_json().lower()


def test_r08_provisional():
    rep = _review(army_result=ValidatorResult(passed=True, provisional=True))
    assert rep.status == "approved" and rep.validation_provisional
    assert reviewer.PROVISIONAL_LABEL in rep.labels and rep.game_data_version == "fixture-1"
    assert "Army checked against unverified game data" in rep.risks
