import typing

import pytest
from pydantic import TypeAdapter, ValidationError

from app.constants import ALL_CLASSES
from app.schemas import (AttackPlan, BaseMap, Candidate, DeploymentStep, Detection, DetectionType,
                         RunOverrideRequest, TrapZone, UserRule, VillageInput)
from tests.samples import base_dup_ids_raw, det


def test_sc01_x_out_of_range():
    with pytest.raises(ValidationError):
        Detection.model_validate(det("a", "town_hall", x=1.2))


def test_sc02_negative_confidence():
    with pytest.raises(ValidationError):
        Detection.model_validate(det("a", "town_hall", conf=-0.1))


def test_sc03_plan_missing_required():
    with pytest.raises(ValidationError):
        AttackPlan.model_validate({"summary": "x"})


def test_sc04_unknown_status():
    with pytest.raises(ValidationError):
        Detection.model_validate(det("a", "town_hall", status="maybe"))


def test_sc05_sc06_war_window():
    with pytest.raises(ValidationError):
        VillageInput(war_start_in_minutes=10)
    with pytest.raises(ValidationError):
        VillageInput(war_start_in_minutes=10, war_end_in_minutes=10)


def test_sc07_unknown_type():
    with pytest.raises(ValidationError):
        Detection.model_validate(det("a", "cannon"))


def test_sc08_duplicate_ids():
    with pytest.raises(ValidationError):
        BaseMap.model_validate(base_dup_ids_raw())


def test_sc09_order_zero_and_half_xy():
    with pytest.raises(ValidationError):
        DeploymentStep(order=0, action="x")
    with pytest.raises(ValidationError):
        DeploymentStep(order=1, action="x", x=0.5)


def test_sc10_duplicate_orders():
    from tests.samples import army_valid, base_clear, plan_for
    plan = plan_for(base_clear(), army_valid()).model_dump()
    plan["deployment"] = [{"order": 1, "action": "a"}, {"order": 1, "action": "b"}]
    with pytest.raises(ValidationError):
        AttackPlan.model_validate(plan)


def test_sc11_rule_kinds():
    with pytest.raises(ValidationError):
        UserRule(id="r", kind="never_use_troop")
    with pytest.raises(ValidationError):
        UserRule(id="r", kind="max_run_cost_usd")
    assert UserRule(id="r", kind="hold_hero_for_war").value == 0


def test_sc12_negative_values():
    base = {"id": "c", "name": "c", "category": "other", "duration_minutes": 5, "cost": 1, "resource": "g"}
    with pytest.raises(ValidationError):
        Candidate(**{**base, "priority": -1})
    with pytest.raises(ValidationError):
        VillageInput(horizon_minutes=0)
    with pytest.raises(ValidationError):
        VillageInput(resources={"gold": -1})


def test_sc13_hero_candidate_and_dup_ids():
    with pytest.raises(ValidationError):
        Candidate(id="c", name="c", category="hero", duration_minutes=5, cost=1, resource="g")
    c = {"id": "c", "name": "c", "category": "other", "duration_minutes": 5, "cost": 1, "resource": "g"}
    with pytest.raises(ValidationError):
        VillageInput(candidates=[c, c])


def test_sc14_source_required():
    d = det("a", "town_hall")
    del d["source"]
    with pytest.raises(ValidationError):
        Detection.model_validate(d)


def test_sc15_detection_type_matches_classes():
    assert typing.get_args(DetectionType) == ALL_CLASSES


def test_sc16_trapzone_min_points():
    with pytest.raises(ValidationError):
        TrapZone(polygon=[{"x": 0, "y": 0}, {"x": 1, "y": 1}], label="possible")


def test_override_union_discriminates_and_forbids_extras():
    ta = TypeAdapter(RunOverrideRequest)
    assert ta.validate_python({"action": "rerun_critic"}).action == "rerun_critic"
    with pytest.raises(ValidationError):
        ta.validate_python({"action": "reject_plan", "detail": {}})
    with pytest.raises(ValidationError):
        ta.validate_python({"action": "rerun_critic", "detail": {"x": 1}})
    with pytest.raises(ValidationError):
        ta.validate_python({"action": "edit_detection", "detail": {"delete_id": "a",
                            "detection": det("a", "town_hall")}})
    with pytest.raises(ValidationError):
        ta.validate_python({"action": "edit_detection", "detail": {}})
