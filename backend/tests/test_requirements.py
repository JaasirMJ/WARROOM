"""Requirements from the problem statement that had no test of their own (see docs/TRACEABILITY.md).

Each test name or docstring carries the spec ID (docs/spec/WARROOM_BUILD_SPEC_v2.md sections 16-17)
or WARROOM_RULES id it proves, so scripts/traceability.py can link requirement -> test.
"""
import importlib.util
import json
import pathlib

from app import config, memory, rules, service, service_rules
from app.agents import critic, verifier
from app.layout import check as layout_check
from app.schemas import (AnalyzeRequest, BaseMap, LayoutBuilding, LayoutCheckRequest, OutcomeRequest, UserRule,
                         VillageInput)
from app.validators.army import validate_army
from app.village.planner import plan_village
from tests.samples import GRID, army_valid, base_clear, det, plan_for, png_bytes, vs_b

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_secrets", ROOT / "scripts" / "check_secrets.py")
check_secrets = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_secrets)


def _analyze(base=None, army=None, **kw):
    rid = service.battle_analyze(AnalyzeRequest(base_map=base or base_clear(), army=army or army_valid(), **kw)).run_id
    service.wait(rid)
    return rid, service.run_status(rid).report


# ---------------------------------------------------------------- Battle use cases
def test_uc_b1_plan_has_overlay_geometry_threat_responses_risks_and_confidence():
    scan = service.battle_scout([png_bytes()])
    _, r = _analyze(base=scan.base_map, scan_id=scan.scan_id)
    p = r.plan
    assert r.status == "approved" and p is not None
    assert p.entry.label and p.funnel and p.funnel_points and len(p.deployment) >= 1
    assert [s.order for s in sorted(p.deployment, key=lambda s: s.order)] == list(range(1, len(p.deployment) + 1))
    assert p.possible_trap_zones and all("uncertain" in z.label or "possible" in z.label for z in p.possible_trap_zones)
    threats = {d.id for d in scan.base_map.detections if d.type in critic.THREAT_TYPES and d.status != "unknown"}
    assert threats <= {t.detection_id for t in p.threat_responses}
    assert r.risks and 0 < r.confidence <= 1 and "recommended" in r.labels


def test_uc_b3_missing_information_asks_one_question_and_runs_nothing():
    """UC-B3: a missing army capacity yields a question and no Tactician call."""
    rid, r = _analyze(army=army_valid(army_capacity=0))
    assert r.status == "needs_info" and len(r.missing_info) == 1
    assert not any(e.agent == "tactician" for e in service.run_events(rid))


def test_uc_b4_non_base_image_asks_for_clearer_image_and_gives_no_plan():
    rid, r = _analyze(base=BaseMap(image_ok=False, detections=[], missing_info=["Image too blurry"]))
    assert r.status == "needs_info" and r.plan is None
    assert any("clear" in q.lower() or "blurry" in q.lower() for q in r.missing_info)


def test_uc_b5_cc_over_capacity_rejected_with_specific_error_and_no_plan():
    army = army_valid(cc_troops={"bravo": 50})
    rid, r = _analyze(army=army)
    assert r.status == "rejected" and r.plan is None
    assert validate_army(army).errors == ["Clan Castle troops use 250 space; Clan Castle troop capacity is 10"]
    assert not any(e.agent == "tactician" for e in service.run_events(rid))


def test_uc_b10_edit_army_revalidates_and_replans_logged():
    from pydantic import TypeAdapter
    from app.schemas import RunOverrideRequest
    rid, r = _analyze()
    new_army = army_valid(troops={"alpha": 12, "bravo": 4})
    service.run_override(rid, TypeAdapter(RunOverrideRequest).validate_python(
        {"action": "edit_army", "detail": {"army": new_army.model_dump()}}))
    service.wait(rid)
    r2 = service.run_status(rid).report
    assert r2.plan is not None and r2.plan.troops_used.get("alpha", 0) <= 12
    assert any(o.action == "edit_army" for o in service.list_overrides(rid))


def test_uc_b20_unverified_data_labels_approval_provisional():
    _, r = _analyze()
    assert r.status == "approved" and "provisional: unverified game data" in r.labels


# ---------------------------------------------------------------- Memory and history (M-01..M-07, H-01, H-02)
def test_m01_m02_saved_run_returned_for_same_th_closest_first():
    rid_a, _ = _analyze()
    far = BaseMap.model_validate({"grid": GRID, "detections": [det("town_hall_1", "town_hall")]})
    _analyze(base=far)
    raw = json.loads((config.settings().data_dir / "runs.json").read_text())
    assert rid_a in [x["run_id"] for x in raw]                           # M-01 persisted
    sims = memory.similar(10, base_clear())
    assert sims and sims[0]["run_id"] == rid_a and sims[0]["distance"] == 0   # M-02 closest first


def test_m03_different_th_and_m04_far_counts_not_returned():
    _analyze()
    assert memory.similar(11, base_clear()) == []                        # M-03
    crowded = BaseMap.model_validate({"grid": GRID, "detections": [
        det(f"it{i}", "inferno_tower") for i in range(6)]})
    assert memory.similar(10, crowded) == []                             # M-04


def test_m05_no_past_runs_gives_no_last_time_line():
    _, r = _analyze()
    assert r.similar_past_runs == []


def test_m06_missing_outcome_reads_not_reported_and_m07_corrupt_file_starts_empty():
    _analyze()
    past = memory.similar(10, base_clear())[0]
    assert "outcome: not reported" in memory.line_for(past)              # M-06
    (config.settings().data_dir / "runs.json").write_text("{not json")
    assert memory.history() == [] and memory.similar(10, base_clear()) == []   # M-07


def test_h01_history_newest_first_and_h02_outcome_persisted():
    # Spec: UC-B17
    rid1, _ = _analyze()
    rid2, _ = _analyze()
    assert [h.run_id for h in service_rules.history()][:2] == [rid2, rid1]      # H-01
    service_rules.run_outcome(rid1, OutcomeRequest(stars=2, destruction=71))
    h = {x.run_id: x for x in service_rules.history()}
    assert h[rid1].outcome.startswith("2 star(s), 71%")                        # H-02


# ---------------------------------------------------------------- Village use cases
def test_e06_vs_b_with_a_stored_rule_blocks_queen():
    """E-06: the hold-Queen rule saved on the Rules page (rules.json) applies to a village plan
    whose request carries no rules."""
    stored = UserRule(id="hold_queen", kind="hold_hero_for_war", hero="Queen", value=0)
    rules.save_rules([stored])
    v = vs_b().model_copy(update={"rules": []})
    res = service.village_plan(v)
    skipped = {s.candidate_id: s for s in res.plan.skipped}
    assert skipped["queen1"].reason_code == "user_rule"
    # a request rule with the same id (here: disabled) overrides the stored one
    off = v.model_copy(update={"rules": [stored.model_copy(update={"enabled": False})]})
    assert "queen1" not in {s.candidate_id for s in service.village_plan(off).plan.skipped if s.reason_code == "user_rule"}


def test_r9_5_c_defense_upgrade_during_war_is_not_blocked():
    v = VillageInput.model_validate({"builders": [{"name": "B1"}], "war_start_in_minutes": 0, "war_end_in_minutes": 600,
                                     "candidates": [{"id": "cannon", "name": "Cannon", "category": "defense",
                                                     "duration_minutes": 120, "cost": 10, "resource": "gold"}],
                                     "resources": {"gold": 100}})
    p = plan_village(v)
    assert [s.candidate_id for s in p.schedule] == ["cannon"] and p.schedule[0].start_minute == 0


def test_r9_5_d_raid_weekend_and_r9_5_f_offense_first_warnings():
    v = VillageInput.model_validate({
        "builders": [{"name": "B1"}], "lab": {}, "war_start_in_minutes": 60, "war_end_in_minutes": 120,
        "raid_windows": [{"start": 0, "end": 100}],
        "candidates": [
            {"id": "wall", "name": "Wall", "category": "defense", "duration_minutes": 30, "cost": 1, "resource": "gold"},
            {"id": "research", "name": "Research", "category": "lab", "duration_minutes": 30, "cost": 1, "resource": "elixir",
             "priority": 0},
            {"id": "research2", "name": "Research 2", "category": "lab", "duration_minutes": 30, "cost": 1,
             "resource": "elixir"},
            {"id": "research3", "name": "Research 3", "category": "lab", "duration_minutes": 30, "cost": 1,
             "resource": "elixir"},
            {"id": "capital", "name": "Capital hall", "category": "other", "duration_minutes": 30, "cost": 1,
             "resource": "capital_gold"}],
        "resources": {"gold": 10, "elixir": 10, "capital_gold": 10}})
    p = plan_village(v)
    assert {s.candidate_id: s.start_minute for s in p.schedule}["research3"] >= 60   # offense lands after war start
    text = " ".join(p.warnings)
    assert "R9.5-d" in text and "R9.5-f" in text


# ---------------------------------------------------------------- Verifier / Critic rules
def _verify(plan, base=None, army=None):
    base, army = base or base_clear(), army or army_valid()
    return verifier.verify(base, army, plan, validate_army(army), "war", [], 0.0)


def test_r10_1_a_army_failure_fails_the_verifier():
    army = army_valid(army_capacity=1)
    rep = _verify(plan_for(base_clear(), army), army=army)
    assert any(c.rule_id == "R10.1-a" for c in rep.failures)


def test_r10_1_c_plan_without_phases_fails():
    rep = _verify(plan_for(base_clear(), army_valid(), phases=[]))
    assert any(c.rule_id == "R10.1-c" for c in rep.failures)


def test_r10_1_d_unknown_building_id_fails():
    base, army = base_clear(), army_valid()
    rep = _verify(plan_for(base, army, priority_targets=["ghost_1"]))
    assert any(c.rule_id == "R10.1-d" and "ghost_1" in c.detail for c in rep.failures)


def test_r3_5_b_and_r3_4_air_army_must_address_the_air_sweeper():
    base = BaseMap.model_validate({"grid": GRID, "detections": [
        det("town_hall_1", "town_hall"), det("air_sweeper_1", "air_sweeper", 0.3, 0.3)]})
    plan = plan_for(base, army_valid(), troops_used={"balloon": 10})
    assert any(o.rule_id == "R3.5-b" for o in critic.rule_objections(base, plan))
    fixed = plan_for(base, army_valid(), troops_used={"balloon": 10}, priority_targets=["air_sweeper_1"])
    assert not any(o.rule_id == "R3.5-b" for o in critic.rule_objections(base, fixed))


def test_r3_5_e_clan_castle_needs_a_lure():
    base = BaseMap.model_validate({"grid": GRID, "detections": [
        det("town_hall_1", "town_hall"), det("cc_1", "clan_castle", 0.5, 0.5)]})
    plan = plan_for(base, army_valid())
    assert any(o.rule_id == "R3.5-e" for o in critic.rule_objections(base, plan))
    lured = plan_for(base, army_valid(), deployment=[{"order": 1, "action": "lure the CC", "target_id": "cc_1"}])
    assert not any(o.rule_id == "R3.5-e" for o in critic.rule_objections(base, lured))


# ---------------------------------------------------------------- Layout soft rules (R8.3)
def _b(id, type, cat, x, y, w=3, h=3):
    return LayoutBuilding(id=id, type=type, category=cat, x=x, y=y, w=w, h=h)


def test_r8_3_b_d_e_f_layout_soft_checks():
    exposed = layout_check(LayoutCheckRequest(slot="home", farming=True, buildings=[
        _b("th", "town_hall", "townhall", 20, 20, 4, 4), _b("ad", "air_defense", "defense", 1, 1),
        _b("gs1", "gold_storage", "resource", 1, 38), _b("gs2", "gold_storage", "resource", 38, 1),
        _b("gb", "giant_bomb", "trap", 2, 20, 1, 1)]))
    soft = {c.rule_id: c for c in exposed.soft}
    assert soft["R8.3-b"].status == "fail" and "coverage" in soft["R8.3-b"].detail          # gaps
    assert soft["R8.3-d"].status == "fail" and "of the edge" in soft["R8.3-d"].detail       # >= 50% outside
    assert soft["R8.3-e"].status == "fail" and "storages average" in soft["R8.3-e"].detail  # storages outside
    assert soft["R8.3-f"].status == "fail" and "Air Mine" in soft["R8.3-f"].detail           # trap paths


# ---------------------------------------------------------------- Cross-cutting
def test_uc_x1_events_are_real_ordered_and_carry_payloads():
    rid, _ = _analyze()
    evs = service.run_events(rid)
    assert [e.ts for e in evs] == sorted(e.ts for e in evs)
    assert all(e.agent and e.status and e.summary for e in evs)
    assert any(e.agent == "critic" and e.payload for e in evs)


def test_uc_x2_every_detection_and_schedule_item_has_a_source():
    scan = service.battle_scout([png_bytes()])
    assert all(d.source and d.status and d.confidence is not None for d in scan.base_map.detections)
    res = service.village_plan(vs_b().model_copy(update={"rules": []}))
    assert all(h.source for h in res.plan.hero_downtime)


def test_uc_x3_cost_after_every_run_includes_scout():
    scan = service.battle_scout([png_bytes()])
    _, r = _analyze(base=scan.base_map, scan_id=scan.scan_id)
    assert r.cost.includes_scout and r.cost.calls >= 1 and r.cost.budget_usd is not None


def test_uc_x8_misconfigured_provider_reports_error_and_village_still_works(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("LLM_API_KEY", "")
    h = service.health()
    assert not h.llm_configured and h.config_error
    assert service.village_plan(vs_b()).plan is not None


def test_uc_x7_vscode_dev_all_starts_backend_and_frontend():
    tasks = json.loads((ROOT / ".vscode" / "tasks.json").read_text())["tasks"]
    dev = next(t for t in tasks if t["label"] == "dev: all")
    assert set(dev["dependsOn"]) == {"backend: run", "frontend: dev"} and dev["dependsOrder"] == "parallel"


# ---------------------------------------------------------------- Safety / repo
def test_sec01_env_ignored_and_tracked_text_has_no_keys():
    assert ".env" in (ROOT / ".gitignore").read_text().splitlines()
    leaks = []
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix in {".py", ".ts", ".tsx", ".json", ".md", ".yml", ".example"} \
                and not any(part in {"node_modules", ".git", ".venv", "dist"} for part in p.parts):
            leaks += check_secrets.scan_text(p.read_text(encoding="utf-8", errors="ignore"), p.name)
    assert leaks == []


def test_e10_ci_reproduces_a_clean_clone_on_the_pinned_toolchain():
    """E-10: the CI e2e job installs from a clean checkout on .python-version / .nvmrc and starts both servers."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    assert "python-version-file: .python-version" in ci and "node-version-file: .nvmrc" in ci
    assert "pip install -r requirements" in ci and "npm ci" in ci
    assert "uvicorn app.main:app" in ci and ("vite preview" in ci or "npm run preview" in ci)


def test_r3_5_a_dead_zone_inside_range_min_is_sent_to_the_dashboard():
    base = BaseMap.model_validate({"grid": GRID, "detections": [det("ss_1", "scattershot", 0.5, 0.5)]})
    ring = next(r for r in service_rules.grid_overlay(base)["ranges"] if r["id"] == "ss_1")
    assert ring["range_min"] == 3 and ring["range_max"] == 10 and ring["targets"] == "both"


def test_scan_history_is_persisted_without_images_newest_first():
    """Dashboard scan history: details of every scan survive a restart; the image does not (it is never written)."""
    a = service.battle_scout([png_bytes()])
    b = service.battle_scout([png_bytes(80, 60)])
    hist = service.scan_history()
    assert [h.scan_id for h in hist[:2]] == [b.scan_id, a.scan_id]
    assert hist[0].kind == "image" and hist[0].detections == len(b.base_map.detections) and hist[0].image_available
    raw = (config.settings().data_dir / "scans.json").read_text()
    assert "png" not in raw.lower() and "base64" not in raw.lower()
    from app import state
    state.reset()                                   # simulate a backend restart (in-memory scans are gone)
    after = service.scan_history()
    assert after[0].scan_id == b.scan_id and not after[0].image_available


def test_r4_1_exact_action_times_must_sit_inside_their_phase():
    """Voice coach timing: every drop, spell and ability at_time is inside its phase window, or the Verifier fails."""
    _, r = _analyze()
    timed = [x.at_time for ph in r.plan.phases for x in [*ph.drops, *ph.spells, *ph.abilities]]
    assert timed and all(t is not None for t in timed)                  # the mock plan times every action
    assert not [c for c in r.verifier.checks if c.rule_id == "R4.1" and c.status == "fail"]
    ph = r.plan.phases[0]
    late = ph.drops[0].model_copy(update={"at_time": "2:59"})
    bad = r.plan.model_copy(update={"phases": [ph.model_copy(update={"drops": [late, *ph.drops[1:]]}), *r.plan.phases[1:]]})
    rep = _verify(bad)
    assert any(c.rule_id == "R4.1" and "outside phase 'funnel'" in c.detail for c in rep.failures)
