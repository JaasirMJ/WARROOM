"""Tests for WARROOM_RULES.md (rule ids in test names)."""
import json
import urllib.error

import pytest
from pydantic import TypeAdapter, ValidationError

from app import coc_api, gameconfig, layout, live, llm, loot, rules_catalog, service, service_rules, war
from app.cost import CostTracker
from app.agents import critic, verifier
from app.grid import Grid, deploy_check, footprints
from app.schemas import (AnalyzeRequest, GridCalibration, HeroLoadout, LayoutBuilding,
                         LayoutCheckRequest, LiveStateRequest, LootRequest, Objection, OverrideLogRequest, Point, ToggleRuleLog,
                         OutcomeRequest, RunOverrideRequest, SiegeInput, SpellCast, UserRule, VillageInput, WarAttack,
                         WarScoreRequest)
from app.validators.army import validate_army
from app.village.planner import plan_village
from app.village.reviewer import review_village
from tests.samples import GRID, army_valid, base_clear, plan_for, png_bytes

OV = TypeAdapter(RunOverrideRequest)


def grid():
    return Grid(GridCalibration.model_validate(GRID))


# ---------------------------------------------------------------- catalog
def test_catalog_covers_every_section():
    sections = {r["section"].split(" ")[0] for r in rules_catalog.catalog()}
    for s in ["0.1", "0.2", "0.3", "0.4", "0.5", "1", "2.1", "2.2", "3.1", "3.2", "3.3", "3.4", "3.5", "4", "5.1", "5.2",
              "5.3", "6", "7", "8.1", "8.2", "8.3", "9.1", "9.2", "9.3", "9.4", "9.5", "9.6", "10.1", "10.2", "11",
              "12.2", "12.3", "12.4", "13", "14"]:
        assert s in sections, s
    ids = [r["id"] for r in rules_catalog.catalog()]
    assert len(ids) == len(set(ids))


# ---------------------------------------------------------------- R0.1 / R3.1 grid + deploy zones
def test_r0_1_grid_round_trip():
    g = grid()
    for u, v in [(0.5, 0.5), (22, 10), (43.5, 43.5)]:
        p = g.to_image(u, v)
        uu, vv = g.to_tile(p)
        assert abs(uu - u) < 1e-6 and abs(vv - v) < 1e-6
    assert g.tile_of(Point(x=0.5, y=0.04)) == (0, 0)


def test_r3_1_deploy_zone_footprint_plus_border_and_traps():
    base = base_clear()
    g = grid()
    fps = footprints(base, g)
    th = next(f for f in fps if f.id == "town_hall_1")
    inside = g.to_image(th.x + 1.5, th.y + 1.5)
    edge = g.to_image(th.x - 0.5, th.y + 1.5)            # 1-tile border
    far = g.to_image(g.n - 0.5, g.n / 2)
    assert not deploy_check(g, fps, inside)[0]
    assert not deploy_check(g, fps, edge)[0]
    ok, why = deploy_check(g, fps, far)
    assert ok and "border strip" in why
    assert not deploy_check(g, fps, Point(x=0.01, y=0.01))[0]          # outside the diamond
    from app.grid import Footprint
    trap = Footprint("t", "giant_bomb", 5, 5, 2, 2, category="trap")
    assert deploy_check(g, [trap], g.to_image(6, 6))[0]                 # traps never block


# ---------------------------------------------------------------- R2.1 army
def test_r2_1_c_siege_needs_workshop_and_cc():
    a = army_valid(siege=SiegeInput(type="log_launcher"), cc_troop_capacity=0, cc_troops={})
    errs = " ".join(validate_army(a).errors)
    assert "needs a Workshop" in errs and "needs a Clan Castle" in errs
    ok = army_valid(siege=SiegeInput(type="log_launcher"), has_workshop=True)
    assert not any("R2.1-c" in e for e in validate_army(ok).errors)
    bad = army_valid(siege=SiegeInput(type="trebuchet"), has_workshop=True)
    assert any("not in game constants" in e for e in validate_army(bad).errors)


def test_r2_1_e_max_four_heroes_and_f_upgrading():
    a = army_valid(heroes_available=["King", "Queen", "Warden", "King2", "King3"])
    assert any("R2.1-e" in e for e in validate_army(a).errors)
    b = army_valid(hero_loadout=[HeroLoadout(name="Queen", upgrading=True)])
    assert any("R2.1-f" in e and "Queen" in e for e in validate_army(b).errors)


def test_r2_1_g_levels_and_h_equipment():
    # Spec: R2.1-g, R2.1-h
    a = army_valid(troop_levels={"alpha": 9}, player_levels={"alpha": 8})
    assert any("exceeds the player's level 8" in e for e in validate_army(a).errors)
    a2 = army_valid(troop_levels={"alpha": 9})
    assert any("current level is unknown" in e for e in validate_army(a2).errors)
    h = army_valid(hero_loadout=[HeroLoadout(name="King", equipment=["rage_vial", "giant_gauntlet", "x"])],
                   unlocked_equipment={"King": ["rage_vial"]})
    errs = " ".join(validate_army(h).errors)
    assert "max 2" in errs and "'giant_gauntlet' is not unlocked" in errs


# ---------------------------------------------------------------- Verifier (R10.1 / R4.1 / R1.1)
def _verify(plan, base=None, army=None, mode="war", rules=()):
    base = base or base_clear()
    army = army or army_valid()
    return verifier.verify(base, army, plan, validate_army(army), mode, list(rules), 0.0)


def _plan_with_phases(base, army, **kw):
    g = Grid(base.grid)
    at = g.to_image(g.n - 0.5, 20)
    phases = [{"name": "main", "start": "0:00", "end": "1:00",
               "drops": [{"unit": "alpha", "count": 5, "at": {"x": at.x, "y": at.y}}], "spells": [], "abilities": []}]
    return plan_for(base, army, phases=phases, **kw)


def test_verifier_passes_good_plan():
    base, army = base_clear(), army_valid()
    rep = _verify(_plan_with_phases(base, army), base, army)
    assert rep.passed, [c for c in rep.checks if c.status == "fail"]


def test_r10_1_b_drop_inside_building_fails():
    base, army = base_clear(), army_valid()
    th = base.detections[0]
    p = _plan_with_phases(base, army)
    p.phases[0].drops[0].at = Point(x=th.x, y=th.y)
    rep = _verify(p, base, army)
    assert not rep.passed and any(c.rule_id == "R10.1-b" and "no-deploy zone" in c.detail for c in rep.failures)


def test_r10_1_b_no_grid_is_a_hard_failure():
    base, army = base_clear(), army_valid()
    p = _plan_with_phases(base, army)
    rep = _verify(p, base.model_copy(update={"grid": None}), army)
    assert any(c.rule_id == "R10.1-b" and "not calibrated" in c.detail for c in rep.failures)


def test_r4_1_phase_times_and_r1_1_mode_and_r10_1_e_counts():
    base, army = base_clear(), army_valid()
    p = _plan_with_phases(base, army)
    p.phases[0].end = "3:30"
    p.phases[0].drops[0].count = 50
    rep = _verify(p, base, army, mode="cwl")
    failed = {c.rule_id for c in rep.failures}
    assert {"R4.1", "R1.1", "R10.1-e"} <= failed


def test_r12_4_user_rules_are_hard_in_verifier():
    base, army = base_clear(), army_valid()
    p = _plan_with_phases(base, army, attack_style="ground")
    rep = _verify(p, base, army, rules=[UserRule(id="hy", kind="allowed_attack_styles", styles=["hybrid"]),
                                        UserRule(id="farm", kind="farming_only")])
    detail = next(c for c in rep.failures if c.rule_id == "R12.4").detail
    assert "'hy'" in detail and "'farm'" in detail


def test_r3_2_spells_anywhere():
    base, army = base_clear(), army_valid()
    p = _plan_with_phases(base, army)
    th = base.detections[0]
    p.phases[0].spells.append(SpellCast(spell="zap", at=Point(x=th.x, y=th.y), trigger="on TH"))
    assert _verify(p, base, army).passed


# ---------------------------------------------------------------- Critic objections (R12.2, R3.5, R12.3)
def test_critic_objections_cite_rules():
    base, army = base_clear(), army_valid()
    objs = critic.rule_objections(base, plan_for(base, army, respond_to=[]))
    assert all(o.rule_id in critic.RULE_IDS for o in objs)
    assert {"W-THREAT", "R3.5-d", "R5.1", "R10.2"} <= {o.rule_id for o in objs}


def test_r12_2_c_unanswered_previous_objection_is_major():
    base, army = base_clear(), army_valid()
    prev = [Objection(id="R5.1:star_reasoning", rule_id="R5.1", reason="x")]
    objs = critic.rule_objections(base, plan_for(base, army), previous=prev)
    assert any(o.rule_id == "R12.2-c" and o.severity == "major" for o in objs)


def test_r12_3_memory_objection_cites_past_run_and_can_be_justified():
    base, army = base_clear(), army_valid()
    past = [{"run_id": "abc12345xyz", "entry_label": "South", "attack_style": "", "stars": 1, "outcome": "1 star(s)"}]
    objs = critic.rule_objections(base, plan_for(base, army), past_runs=past)
    mem = next(o for o in objs if o.rule_id == "R12.3")
    assert mem.past_run_id == "abc12345xyz" and mem.severity == "major"
    p = plan_for(base, army, objection_responses=[{"objection_id": mem.id, "action": "justified", "note": "stronger army"}])
    mem2 = next(o for o in critic.rule_objections(base, p, past_runs=past) if o.rule_id == "R12.3")
    assert mem2.severity == "minor" and "justified" in mem2.reason


def test_r12_2_b_uncited_llm_objection_is_rejected_and_retried(monkeypatch):
    calls = []

    def fake(kind, system, user, tracker, tool_schema, **kw):
        tracker.add(0, 0)
        calls.append(user)
        return {"approved": False, "objections": [{"id": "x", "rule_id": "MADE_UP", "reason": "vibes"}]}
    monkeypatch.setattr(llm, "complete_json", fake)
    base, army = base_clear(), army_valid()
    with pytest.raises(llm.AgentError):
        critic.run(base, army, plan_for(base, army), CostTracker())
    assert len(calls) == 2 and "do not cite a valid rule id" in calls[1]


# ---------------------------------------------------------------- pipeline (R12.1/12.2)
def _run(base=None, army=None, **kw):
    rid = service.battle_analyze(AnalyzeRequest(base_map=base or base_clear(), army=army or army_valid(), **kw)).run_id
    service.wait(rid)
    return rid, service.run_status(rid).report


def test_pipeline_mock_full_rules_flow():
    scan = service.battle_scout([png_bytes()])
    rid = service.battle_analyze(AnalyzeRequest(scan_id=scan.scan_id, base_map=scan.base_map, army=army_valid(), mode="war")).run_id
    service.wait(rid)
    r = service.run_status(rid).report
    assert r.status == "approved" and r.verifier.passed and r.rounds_used == 2
    assert r.stop_reason.startswith("approved") and r.plan.phases and r.plan.live_calls
    assert all(resp.action == "fixed" for resp in r.plan.objection_responses)
    agents = [e.agent for e in service.run_events(rid)]
    assert agents.count("verifier") == 2 and agents.count("critic") == 2


def test_r12_2_a_hard_failure_never_reaches_user():
    rid, r = _run(base=base_clear().model_copy(update={"grid": None}))
    assert r.status == "rejected" and r.plan is None
    assert r.stop_reason.startswith("hard_rule_failure") and any("R10.1-b" in h for h in r.hard_failures)
    assert r.rounds_used == gameconfig.get("battle", "max_critique_rounds")


def test_r12_2_d_max_rounds_from_config(tmp_path, monkeypatch):
    c = json.load(open(gameconfig.path()))
    c["battle"]["max_critique_rounds"] = 1
    p = tmp_path / "c.json"
    p.write_text(json.dumps(c))
    monkeypatch.setenv("GAME_CONSTANTS_PATH", str(p))
    rid, r = _run()
    assert r.rounds_used == 1 and r.status == "rejected" and r.stop_reason.startswith("max_rounds")


def test_mode_is_used():
    rid, r = _run(mode="farming")
    assert r.plan.mode == "farming" and r.mode == "farming"


# ---------------------------------------------------------------- memory (R12.3)
def test_memory_resave_keeps_reported_outcome():
    """Regression: a re-check (edit_drop) re-saved the run and erased the user's reported outcome."""
    rid, r = _run()
    service_rules.run_outcome(rid, OutcomeRequest(stars=1, what_failed="funnel collapsed"))
    th = base_clear().detections[0]
    service.run_override(rid, OV.validate_python({"action": "edit_drop", "detail": {"phase": 1, "drop": 0, "at": {"x": th.x, "y": th.y}}}))
    service.wait(rid)
    h = next(x for x in service_rules.history() if x.run_id == rid)
    assert h.outcome.startswith("1 star(s)") and h.entry_label


def test_memory_outcome_similar_and_critic_cites_it():
    # Spec: UC-B14, E-08, M-02
    rid, r = _run()
    service_rules.run_outcome(rid, OutcomeRequest(stars=1, destruction=48, what_failed="ran out of time"))
    assert service_rules.history()[0].outcome.startswith("1 star(s), 48%")
    rid2, r2 = _run()
    assert r2.similar_past_runs and r2.similar_past_runs[0]["run_id"] == rid
    from app.memory import line_for
    line = line_for(r2.similar_past_runs[0])
    assert "similar defense counts" in line and "same layout" not in line and "1 star(s), 48%" in line
    mem = [o for o in r2.objections if o.rule_id == "R12.3"] + \
        [e for e in service.run_events(rid2) if e.agent == "critic" and "R12.3" in json.dumps(e.payload)]
    assert mem, "critic should cite the failed past run"


# ---------------------------------------------------------------- overrides
def test_override_log_action_must_match_detail():
    """Regression (found by mypy): a lock_builder log used to accept a toggle_rule detail."""
    ta = TypeAdapter(OverrideLogRequest)
    with pytest.raises(ValidationError):
        ta.validate_python({"action": "lock_builder", "detail": {"rule_id": "r1", "enabled": False}})
    assert ta.validate_python({"action": "toggle_rule", "detail": {"rule_id": "r1", "enabled": False}}).action == "toggle_rule"


def test_approve_edit_drop_edit_grid_toggle_rule():
    rid, r = _run()
    service.run_override(rid, OV.validate_python({"action": "approve_plan", "detail": {"note": "looks good"}}))
    assert service.run_status(rid).report.human_decision == "approved"
    th = base_clear().detections[0]
    service.run_override(rid, OV.validate_python({"action": "edit_drop", "detail": {"phase": 1, "drop": 0, "at": {"x": th.x, "y": th.y}}}))
    service.wait(rid)
    r2 = service.run_status(rid).report
    assert r2.plan is None and any("R10.1-b" in h for h in r2.hard_failures)
    with pytest.raises(service.ApiError):
        service.run_override(rid, OV.validate_python({"action": "edit_drop", "detail": {"phase": 9, "drop": 0, "at": {"x": 0, "y": 0}}}))
    service.run_override(rid, OV.validate_python({"action": "edit_grid", "detail": {"grid": GRID}}))
    service.wait(rid)
    service.put_rules([UserRule(id="r1", kind="farming_only")])
    service.log_override(ToggleRuleLog(action="toggle_rule", detail={"rule_id": "r1", "enabled": False}))
    assert service.get_rules()[0].enabled is False
    assert {"approve_plan", "edit_drop", "edit_grid", "toggle_rule"} <= {o.action for o in service.list_overrides()}


# ---------------------------------------------------------------- live calls (R10.2)
def test_r10_2_live_calls():
    rid, r = _run()
    res = service_rules.run_live_call(rid, LiveStateRequest(elapsed="1:35", destruction=40, th_alive=True))
    assert res.remaining_s == 85 and res.stars_now == 0
    assert any("Drop remaining troops" in a for a in res.advice)
    res2 = service_rules.run_live_call(rid, LiveStateRequest(elapsed="1:35", destruction=60, th_alive=False))
    assert res2.stars_now == 2 and not any(c.fired for c in res2.calls)
    assert live.stars(100, False) == 3


# ---------------------------------------------------------------- layout (R8)
def B(id, type, cat, x, y, w=3, h=3):
    return LayoutBuilding(id=id, type=type, category=cat, x=x, y=y, w=w, h=h)


def test_r8_hard_and_soft_checks():
    bad = layout.check(LayoutCheckRequest(slot="war", war_state="battle", buildings=[
        B("th", "town_hall", "townhall", 2, 2, 4, 4), B("ad", "air_defense", "defense", 4, 4), B("x", "cannon", "defense", 43, 43)]))
    fails = {c.rule_id for c in bad.hard if c.status == "fail"}
    assert {"R8.1", "R8.2"} <= fails and not bad.editable_now
    soft = {c.rule_id: c for c in bad.soft}
    assert soft["R8.3-a"].status == "fail" and soft["R8.3-g"].status == "not_checked"
    good = layout.check(LayoutCheckRequest(slot="home", buildings=[
        B("th", "town_hall", "townhall", 20, 20, 4, 4), B("it", "inferno_tower", "defense", 18, 18, 2, 2),
        B("ad", "air_defense", "defense", 24, 20), B("cc", "clan_castle", "clan_castle", 20, 25)]))
    assert good.passed_hard
    s = {c.rule_id: c for c in good.soft}
    assert s["R8.3-a"].status == "pass" and s["R8.3-h"].status == "pass"


def test_layout_from_scanned_base():
    r = service_rules.layout_check_base(base_clear(), 10, "home", "none", False)
    assert r.hard and r.soft


# ---------------------------------------------------------------- loot (R6) / war (R11)
def test_r6_loot_refuses_without_table_then_estimates(tmp_path, monkeypatch):
    assert loot.estimate(LootRequest(defender_th=10, attacker_th=10, storages={"gold": 1000})).available is False
    c = json.load(open(gameconfig.path()))
    c["loot"].update({"storage_pct": {"10": 10}, "storage_cap": {"10": 50}, "attacking_down_multiplier": {"1": 0.5}})
    p = tmp_path / "c.json"
    p.write_text(json.dumps(c))
    monkeypatch.setenv("GAME_CONSTANTS_PATH", str(p))
    r = loot.estimate(LootRequest(defender_th=10, attacker_th=11, storages={"gold": 1000}, collectors={"gold": 100}))
    assert r.available and r.estimate["gold"] == int(50 * 0.5) + int(100 * 0.5 * 0.5)


def test_r11_war_score_best_attack_and_tiebreak():
    req = WarScoreRequest(bases_per_side=2, attacks=[
        WarAttack(attacker="a", side="us", target_base="1", stars=2, destruction=80),
        WarAttack(attacker="b", side="us", target_base="1", stars=3, destruction=100),
        WarAttack(attacker="c", side="them", target_base="1", stars=3, destruction=100),
        WarAttack(attacker="d", side="them", target_base="2", stars=0, destruction=40)])
    r = war.score(req)
    assert r.stars == {"us": 3, "them": 3} and r.destruction == {"us": 50.0, "them": 70.0}
    assert r.best_per_base["us:1"]["attacker"] == "b"
    assert r.winner == "them"  # tie on stars, them has 70% avg vs us 50%


# ---------------------------------------------------------------- CoC API (R14)
def test_r14_coc_api_with_fake_transport(monkeypatch):
    monkeypatch.setenv("COC_API_TOKEN", "t")
    seen = []

    def fake(req, timeout):
        seen.append(req.full_url)
        if "currentwar" in req.full_url:
            return json.dumps({"state": "preparation", "startTime": "20261206T120000.000Z", "endTime": "20261207T120000.000Z"}).encode()
        return json.dumps({"tag": "#2PP", "name": "x", "townHallLevel": 15,
                           "troops": [{"name": "P.E.K.K.A", "level": 9, "village": "home"},
                                      {"name": "Raged Barbarian", "level": 5, "village": "builderBase"}],
                           "heroes": [{"name": "Barbarian King", "level": 80, "village": "home",
                                       "equipment": [{"name": "Rage Vial", "level": 10}]}],
                           "spells": [{"name": "Rage Spell", "level": 6, "village": "home"}]}).encode()
    coc_api.set_opener(fake)
    try:
        p = service_rules.coc("player", "2pp")
        assert p["town_hall"] == 15 and p["player_levels"]["pekka"] == 9 and "raged_barbarian" not in p["player_levels"]
        assert p["equipped"]["barbarian_king"] == ["rage_vial"] and seen[0].endswith("/players/%232PP")
        from datetime import datetime, timezone
        w = coc_api.current_war("#ABC", now=datetime(2026, 12, 5, 12, tzinfo=timezone.utc))
        assert w["war_windows"][0] == {"start": 1440, "end": 2880, "label": "war Battle Day (api)"}

        def denied(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)
        coc_api.set_opener(denied)
        with pytest.raises(service.ApiError) as e:
            service_rules.coc("player", "#2PP")
        assert e.value.status == 403 and "allowed IP" in e.value.message
    finally:
        coc_api.set_opener(coc_api._default_open)
    monkeypatch.delenv("COC_API_TOKEN")
    with pytest.raises(service.ApiError) as e2:
        service_rules.coc("player", "#2PP")
    assert e2.value.status == 503


# ---------------------------------------------------------------- village (R9)
def cand(id, category="defense", dur=60, cost=10, res="gold", **kw):
    return {"id": id, "name": id, "category": category, "duration_minutes": dur, "cost": cost, "resource": res, **kw}


def V(**kw):
    d = {"builders": [{"name": "B1"}], "resources": {"gold": 1000, "elixir": 1000, "dark": 1000}}
    d.update(kw)
    return VillageInput.model_validate(d)


def sk(plan):
    return {s.candidate_id: s for s in plan.skipped}


def sc(plan):
    return {s.candidate_id: s for s in plan.schedule}


def test_r9_2_pet_house_and_blacksmith_slots():
    v = V(pet_house={}, blacksmith={"minutes_remaining": 30},
          candidates=[cand("p1", "pet", 100), cand("p2", "pet", 100), cand("e1", "equipment", 50, res="ore")],
          resources={"gold": 100, "ore": 100})
    p = plan_village(v)
    s = sc(p)
    assert s["p1"].slot == "pet_house" and s["p2"].start_minute == 100 and s["e1"].start_minute == 30
    assert review_village(v, p).approved
    v2 = V(candidates=[cand("p1", "pet")])
    assert sk(plan_village(v2))["p1"].reason_code == "no_slot"


def test_r9_4_a_storage_cap_and_b_income_wait():
    # Spec: R9.4-a, R9.4-b
    v = V(storage_caps={"gold": 500}, candidates=[cand("big", cost=600)])
    assert sk(plan_village(v))["big"].reason_code == "exceeds_storage_cap"
    v2 = V(resources={"gold": 0}, income_per_hour={"gold": 60}, candidates=[cand("a", cost=90)])
    p = plan_village(v2)
    assert sc(p)["a"].start_minute == 90 and "waits" in sc(p)["a"].reason
    assert review_village(v2, p).approved
    row = p.ledger[0]
    assert row.resource == "gold" and row.total_cost == 90


def test_r9_5_b_cwl_conflict_and_user_override():
    base = dict(heroes=[{"name": "King"}], cwl_windows=[{"start": 100, "end": 200}],
                candidates=[cand("k", "hero", 150, hero="King")])
    assert sk(plan_village(V(**base)))["k"].reason_code == "cwl_conflict"
    p = plan_village(V(**base, allow_hero_upgrade_during_war=True))
    assert "k" in sc(p)
    r = V(**base, rules=[{"id": "nocwl", "kind": "no_hero_upgrade_during_cwl"}])
    assert sk(plan_village(r))["k"].reason_code == "user_rule"


def test_r9_3_th_max_levels(tmp_path, monkeypatch):
    c = json.load(open(gameconfig.path()))
    c["max_levels_by_th"] = {"12": {"cannon": 17}}
    p = tmp_path / "c.json"
    p.write_text(json.dumps(c))
    monkeypatch.setenv("GAME_CONSTANTS_PATH", str(p))
    v = V(town_hall=12, candidates=[cand("c1", name="Cannon", target_level=18) | {"name": "Cannon"}])
    assert sk(plan_village(v))["c1"].reason_code == "exceeds_th_max"


def test_r9_4_c_magic_item_and_r12_4_max_builders_on_walls():
    v = V(magic_items={"book_of_building": 1}, candidates=[cand("d", dur=500, use_book=True)])
    p = plan_village(v)
    assert sc(p)["d"].finish_minute == sc(p)["d"].start_minute and p.items_spent == {"book_of_building": 1}
    assert review_village(v, p).approved
    wall_rule = {"id": "w2", "kind": "max_builders_on_category", "category": "wall", "value": 2}
    w = V(builders=[{"name": f"B{i}"} for i in range(4)], rules=[wall_rule],
          candidates=[cand(f"w{i}", "wall", 60) for i in range(4)])
    pw = plan_village(w)
    starts = sorted(s.start_minute for s in pw.schedule)
    assert starts == [0, 0, 60, 60] and review_village(w, pw).approved


def test_village_reviewer_catches_new_violations():
    v = V(storage_caps={"gold": 5}, heroes=[{"name": "King"}], cwl_windows=[{"start": 0, "end": 100}],
          candidates=[cand("a", cost=10), cand("k", "hero", 50, hero="King")])
    p = plan_village(V(heroes=[{"name": "King"}], candidates=[cand("a", cost=10), cand("k", "hero", 50, hero="King")]))
    probs = " | ".join(review_village(v, p).problems)
    assert "storage cap" in probs and "overlaps CWL" in probs


def test_village_soft_warnings_and_conflicts():
    v = V(builders=[{"name": "B1"}, {"name": "B2"}], heroes=[{"name": "King", "upgrading_minutes_remaining": 300}],
          war_windows=[{"start": 100, "end": 200}], candidates=[cand("d", dur=60)])
    p = plan_village(v)
    text = " ".join(p.warnings)
    assert "idle" in text and "R9.5-e" in text and p.conflicts
