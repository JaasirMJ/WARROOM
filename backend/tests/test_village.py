import random

import pytest
from pydantic import ValidationError

from app import service
from app.schemas import ScheduleItem, VillageInput
from app.village.planner import plan_village
from app.village.reviewer import review_village
from tests.samples import vs_a, vs_b, vs_c


def by_id(plan):
    return {s.candidate_id: s for s in plan.schedule}, {s.candidate_id: s for s in plan.skipped}


def cand(id, category="defense", dur=60, cost=1, res="gold", **kw):
    return {"id": id, "name": id, "category": category, "duration_minutes": dur, "cost": cost, "resource": res, **kw}


def vi(**kw):
    d = {"builders": [{"name": "B1"}], "resources": {"gold": 10 ** 9, "dark": 10 ** 9, "elixir": 10 ** 9}}
    d.update(kw)
    return VillageInput.model_validate(d)


def test_vl01_vs_a():
    # Spec: UC-V1
    v = vs_a()
    plan = plan_village(v)
    sched, skip = by_id(plan)
    assert sched["research"].slot == "lab" and sched["research"].start_minute == 0
    assert skip["king1"].reason_code == "war_conflict" and "180-4500" in skip["king1"].reason
    assert {sched["cannon"].slot, sched["mine"].slot} == {"builder:B1", "builder:B2"}
    assert sched["cannon"].start_minute == sched["mine"].start_minute == 180
    assert review_village(v, plan).approved


def test_vl02_vs_b_user_rule_before_war_rule():
    _, skip = by_id(plan_village(vs_b()))
    assert skip["queen1"].reason_code == "user_rule" and "hold_queen" in skip["queen1"].reason


def test_vl03_vs_c_exact_shortfalls():
    # Spec: UC-V4
    plan = plan_village(vs_c())
    _, skip = by_id(plan)
    assert plan.schedule == [] and len(skip) == 3
    assert all(s.reason_code == "insufficient_resources" for s in skip.values())
    assert "short by 400" in skip["cannon"].reason
    assert "short by 350" in skip["mine"].reason
    assert "short by 250" in skip["research"].reason


def test_vl04_hero_finishing_before_war_allowed():
    v = vi(heroes=[{"name": "King"}], war_start_in_minutes=500, war_end_in_minutes=900,
           candidates=[cand("k", "hero", 500, hero="King")])
    assert by_id(plan_village(v))[0]["k"].finish_minute == 500


def test_vl05_vl06_war_conflict():
    # Spec: UC-V2, R9.5-a
    for dur, start_free in ((600, 0), (2000, 0)):
        v = vi(builders=[{"name": "B1", "minutes_remaining": start_free}], heroes=[{"name": "King"}],
               war_start_in_minutes=500, war_end_in_minutes=900, candidates=[cand("k", "hero", dur, hero="King")])
        assert by_id(plan_village(v))[1]["k"].reason_code == "war_conflict"


def test_vl07_lab_sequential_by_priority():
    v = vi(candidates=[cand("r2", "lab", 100, priority=5), cand("r1", "lab", 100, priority=1)])
    s, _ = by_id(plan_village(v))
    assert s["r1"].start_minute == 0 and s["r2"].start_minute == 100


def test_vl08_builders_time_ordered():
    # Spec: R9.1 (one builder, one active upgrade)
    v = vi(builders=[{"name": "B1", "minutes_remaining": 50}, {"name": "B2", "minutes_remaining": 10}],
           candidates=[cand("a", dur=100), cand("b", dur=200)])
    s, _ = by_id(plan_village(v))
    assert s["a"].slot == "builder:B2" and s["a"].start_minute == 10
    assert s["b"].slot == "builder:B1" and s["b"].start_minute == 50


def test_vl09_no_war_hero_rule_not_applied():
    # Spec: UC-V6
    v = vi(heroes=[{"name": "Queen"}], candidates=[cand("q", "hero", 100, hero="Queen")],
           rules=[{"id": "h", "kind": "hold_hero_for_war", "hero": "Queen"}])
    assert "q" in by_id(plan_village(v))[0]
    assert any("war" in m.lower() for m in review_village(v, plan_village(v)).missing_info)


def test_vl10_locked_builders():
    v = vi(builders=[{"name": "B1", "locked": True}, {"name": "B2"}], candidates=[cand("a"), cand("b")])
    s, _ = by_id(plan_village(v))
    assert all(x.slot == "builder:B2" for x in s.values())
    v2 = vi(builders=[{"name": "B1", "locked": True}], candidates=[cand("a")])
    assert by_id(plan_village(v2))[1]["a"].reason_code == "no_slot"


def test_vl11_beyond_horizon():
    # Spec: UC-V10
    v = vi(horizon_minutes=100, builders=[{"name": "B1", "minutes_remaining": 50}], candidates=[cand("a", dur=60)])
    assert by_id(plan_village(v))[1]["a"].reason_code == "beyond_horizon"


def test_vl12_hero_upgrading_past_war_start():
    v = vi(heroes=[{"name": "King", "upgrading_minutes_remaining": 800}],
           war_start_in_minutes=500, war_end_in_minutes=900)
    plan = plan_village(v)
    assert plan.warnings and plan.hero_downtime[0].source == "in_progress"


def test_vl14_skipped_consumes_nothing():
    v = vi(resources={"gold": 10}, candidates=[cand("big", cost=100, priority=0), cand("small", cost=10, priority=1)])
    s, k = by_id(plan_village(v))
    assert "big" in k and s["small"].start_minute == 0


def test_vl15_reviewer_rejects_overlap():
    v = vi(candidates=[cand("a", dur=100), cand("b", dur=100)])
    plan = plan_village(v)
    plan.schedule[1] = plan.schedule[1].model_copy(update={"start_minute": 50, "finish_minute": 150})
    r = review_village(v, plan)
    assert not r.approved and any("Overlap on builder:B1" in p for p in r.problems)


def test_vl16_reviewer_rejects_hero_overlap():
    v = vi(builders=[{"name": "B1"}, {"name": "B2"}], heroes=[{"name": "King"}],
           candidates=[cand("k1", "hero", 100, hero="King"), cand("k2", "hero", 100, hero="King")])
    plan = plan_village(v)
    plan.schedule = [s.model_copy(update={"start_minute": 0, "finish_minute": 100}) for s in plan.schedule]
    r = review_village(v, plan)
    assert not r.approved and any("Overlapping upgrades of King" in p for p in r.problems)


def test_vl17_invalid_input():
    with pytest.raises(ValidationError):
        VillageInput.model_validate({"builders": [{"name": "B1", "minutes_remaining": -5}]})
    with pytest.raises(ValidationError):
        VillageInput.model_validate({"builders": [{"name": ""}]})


def test_vl18_reviewer_output_fields():
    r = review_village(vs_a(), plan_village(vs_a()))
    assert "recommended" in r.labels and isinstance(r.risks, list) and isinstance(r.missing_info, list)


def test_vl19_hero_upgrading_new_upgrade_waits():
    # Spec: UC-V9
    v = vi(heroes=[{"name": "King", "upgrading_minutes_remaining": 240}], candidates=[cand("k", "hero", 60, hero="King")])
    assert by_id(plan_village(v))[0]["k"].start_minute >= 240


def test_vl20_two_upgrades_same_hero_sequential():
    v = vi(builders=[{"name": "B1"}, {"name": "B2"}], heroes=[{"name": "King"}],
           candidates=[cand("k1", "hero", 100, hero="King"), cand("k2", "hero", 100, hero="King")])
    s, _ = by_id(plan_village(v))
    assert s["k2"].start_minute >= s["k1"].finish_minute


def test_vl21_vl22_unknown_and_unavailable_hero():
    v = vi(heroes=[{"name": "Queen", "available": False}],
           candidates=[cand("k", "hero", 60, hero="King"), cand("q", "hero", 60, hero="Queen")])
    _, k = by_id(plan_village(v))
    assert k["k"].reason_code == "unknown_hero" and k["q"].reason_code == "hero_unavailable"


def test_vl23_none_tasks_parallel():
    v = vi(builders=[], candidates=[cand(f"n{i}", "other", 100, uses="none") for i in range(3)])
    s, _ = by_id(plan_village(v))
    assert [x.start_minute for x in s.values()] == [0, 0, 0] and all(x.slot == "none" for x in s.values())


def test_vl24_reviewer_injected_problems():
    # Spec: UC-V8
    v = vi(builders=[{"name": "B1", "locked": True}, {"name": "B2"}], horizon_minutes=500,
           candidates=[cand("a", dur=100)])
    plan = plan_village(v)
    bad = ScheduleItem(candidate_id="a", name="a", category="defense", slot="builder:B1",
                       start_minute=450, finish_minute=550, reason="x")
    plan.schedule = [bad, bad.model_copy(update={"slot": "builder:B2", "start_minute": 0, "finish_minute": 100}),
                     bad.model_copy(update={"candidate_id": "ghost"})]
    probs = " | ".join(review_village(v, plan).problems)
    for needle in ("locked builder 'B1'", "Unknown candidate id 'ghost'", "appears 2 times", "past the horizon"):
        assert needle in probs, needle


def test_vl13_property_random_inputs():
    rng = random.Random(1234)
    for _ in range(300):
        heroes = [{"name": h, **({"upgrading_minutes_remaining": rng.randint(0, 3000)} if rng.random() < .3 else {})}
                  for h in ("King", "Queen")]
        cands = []
        for i in range(rng.randint(0, 10)):
            cat = rng.choice(["lab", "hero", "defense", "economy", "other"])
            c = cand(f"c{i}", cat, rng.randint(1, 4000), rng.randint(0, 500), rng.choice(["gold", "elixir"]))
            if cat == "hero":
                c["hero"] = rng.choice(["King", "Queen", "Ghost"])
            if cat == "other" and rng.random() < .3:
                c["uses"] = "none"
            cands.append(c)
        war = {}
        if rng.random() < .6:
            ws = rng.randint(0, 5000)
            war = {"war_start_in_minutes": ws, "war_end_in_minutes": ws + rng.randint(1, 3000)}
        v = VillageInput.model_validate({
            "builders": [{"name": f"B{j}", "minutes_remaining": rng.choice([None, rng.randint(0, 2000)]),
                          "locked": rng.random() < .2} for j in range(rng.randint(0, 4))],
            "lab": {"minutes_remaining": rng.choice([None, rng.randint(0, 2000)])},
            "heroes": heroes, "candidates": cands,
            "resources": {"gold": rng.randint(0, 2000), "elixir": rng.randint(0, 2000)},
            "horizon_minutes": rng.randint(1000, 10080),
            "rules": [{"id": "h", "kind": "hold_hero_for_war", "value": rng.randint(0, 300)}] if rng.random() < .3 else [],
            **war,
        })
        plan = plan_village(v)
        review = review_village(v, plan)
        assert review.approved, review.problems
        assert len(plan.schedule) + len(plan.skipped) == len(cands)


def test_a11_village_endpoint():
    r = service.village_plan(vs_a())
    assert r.review.approved and len(r.plan.schedule) == 3
