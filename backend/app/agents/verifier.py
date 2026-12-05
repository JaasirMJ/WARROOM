"""Verifier agent (WARROOM_RULES 12.1): runs every [HARD] rule on a draft plan, in code.

Returns a pass/fail list keyed by rule id. Any "fail" means the plan cannot reach the user.
"not_checked" is used only where the input needed for a check is genuinely absent, and the
check says why.
"""
from __future__ import annotations

from collections import Counter
from typing import Optional

from .. import gameconfig
from ..grid import Grid, deploy_check, footprints
from ..rules import check_battle
from ..schemas import (ArmyInput, AttackPlan, BaseMap, UserRule, ValidatorResult, VerifierCheck,
                       VerifierReport)
from ..validators.army import all_heroes, validate_plan_against_army


def seconds(t: str) -> int:
    m, s = t.split(":")
    return int(m) * 60 + int(s)


def verify(base: BaseMap, army: ArmyInput, plan: AttackPlan, army_result: ValidatorResult,
           mode: str, user_rules: list[UserRule], cost_usd: float) -> VerifierReport:
    checks: list[VerifierCheck] = []

    def add(rule_id: str, title: str, errors: list[str], ok_detail: str = "ok", not_checked: Optional[str] = None):
        if not_checked:
            checks.append(VerifierCheck(rule_id=rule_id, title=title, status="not_checked", detail=not_checked))
        else:
            checks.append(VerifierCheck(rule_id=rule_id, title=title, status="fail" if errors else "pass",
                                        detail="; ".join(errors) if errors else ok_detail))

    # R10.1-a army passes 2.1
    add("R10.1-a", "Army passes 2.1", army_result.errors)

    # R1.1 mode
    add("R1.1", "Plan mode matches the requested battle mode",
        [] if plan.mode == mode else [f"plan mode '{plan.mode}' but the request is '{mode}'"])

    # plan vs army pools (2.1 via 10.1)
    pva = validate_plan_against_army(plan, army)
    add("R10.1-e", "Plan uses only what the army has", pva.errors)

    # R2.1-e heroes in the plan
    max_heroes = int(gameconfig.get("battle", "max_heroes", default=4))
    hero_errs = []
    if len(set(plan.heroes_used)) > max_heroes:
        hero_errs.append(f"{len(set(plan.heroes_used))} heroes used; max {max_heroes}")
    available = set(all_heroes(army))
    for ability in [ab for ph in plan.phases for ab in ph.abilities]:
        if ability.hero not in plan.heroes_used:
            hero_errs.append(f"ability for '{ability.hero}' who is not in heroes_used")
    add("R2.1-e", "Hero loadout limits", hero_errs)
    if plan.siege_used and int(gameconfig.get("battle", "max_siege_machines", default=1)) < 1:
        add("R2.1-c", "Siege machines", ["siege machines disabled by config"])

    # R10.1-e drops across phases vs plan pools
    drop_errs = []
    totals: Counter = Counter()
    for ph in plan.phases:
        for d in ph.drops:
            totals[(d.kind, d.unit)] += d.count
    pools = {"troop": plan.troops_used, "cc": plan.cc_troops_used}
    for (kind, unit), n in totals.items():
        if kind in pools and n > pools[kind].get(unit, 0):
            drop_errs.append(f"{n} {kind} '{unit}' dropped but the plan lists {pools[kind].get(unit, 0)}")
        if kind == "hero":
            if unit not in plan.heroes_used:
                drop_errs.append(f"hero '{unit}' dropped but not in heroes_used")
            elif unit not in available:
                drop_errs.append(f"hero '{unit}' is not available")
            if n > 1:
                drop_errs.append(f"hero '{unit}' dropped {n} times")
        if kind == "siege" and unit != plan.siege_used:
            drop_errs.append(f"siege '{unit}' dropped but plan.siege_used is {plan.siege_used!r}")
    spell_counts: Counter = Counter(s.spell for ph in plan.phases for s in ph.spells)
    for sp, n in spell_counts.items():
        have = plan.spells_used.get(sp, 0) + plan.cc_spells_used.get(sp, 0)
        if n > have:
            drop_errs.append(f"{n} '{sp}' spells cast but the plan lists {have}")
    add("R10.1-e", "Phase drops and spells fit the plan", drop_errs)

    # R4.1 phase times within the timer
    timer = gameconfig.timer_seconds()
    t_errs = []
    for ph in plan.phases:
        a, b = seconds(ph.start), seconds(ph.end)
        if not (0 <= a <= b <= timer):
            t_errs.append(f"phase '{ph.name}' {ph.start}-{ph.end} is outside 0:00-{timer // 60}:{timer % 60:02d} or reversed")
    for lc in plan.live_calls:
        if not 0 <= seconds(lc.at) <= timer:
            t_errs.append(f"live call at {lc.at} is outside the battle timer")
    for ph in plan.phases:      # exact action times (voice coach) must sit inside their phase window
        a, b = seconds(ph.start), seconds(ph.end)
        timed = ([(f"{d.unit} drop", d.at_time) for d in ph.drops] + [(f"{c.spell} spell", c.at_time) for c in ph.spells]
                 + [(f"{x.hero} ability", x.at_time) for x in ph.abilities])
        for what, t in timed:
            if t is not None and not a <= seconds(t) <= b:
                t_errs.append(f"{what} at {t} is outside phase '{ph.name}' {ph.start}-{ph.end}")
    add("R4.1", "Phase and live-call times within the battle timer", t_errs)
    if not plan.phases:
        checks.append(VerifierCheck(rule_id="R10.1-c", title="Plan has timed phases", status="fail",
                                    detail="no phases: RULES 10 requires timed phases"))

    # R10.1-d referenced ids exist
    known = {d.id for d in base.detections}
    refs = (list(plan.priority_targets) + [t.detection_id for t in plan.threat_responses]
            + [s.target_id for s in plan.deployment if s.target_id]
            + [lc.target_id for lc in plan.live_calls if lc.target_id])
    add("R10.1-d", "Referenced building ids exist", [f"unknown id '{r}'" for r in refs if r not in known])

    # R3.1 / R10.1-b deploy zones (spells exempt, R3.2)
    drops = [(ph.name, i, d) for ph in plan.phases for i, d in enumerate(ph.drops)]
    if not drops:
        add("R10.1-b", "Drop points in valid deploy zones", ["no unit drops in any phase"])
    elif base.grid is None:
        add("R10.1-b", "Drop points in valid deploy zones",
            ["grid not calibrated: deploy zones cannot be verified; calibrate the grid (4 corners) and re-run"])
    else:
        try:
            grid = Grid(base.grid)
        except ValueError as exc:
            add("R10.1-b", "Drop points in valid deploy zones", [f"invalid grid calibration: {exc}"])
        else:
            fps = footprints(base, grid)
            errs: list[str] = []
            notes: list[str] = []
            for name, i, d in drops:
                for label, pt in (("at", d.at), ("to", d.to)):
                    if pt is None:
                        continue
                    ok, why = deploy_check(grid, fps, pt)
                    (notes if ok else errs).append(f"{name} drop {i + 1} ({d.unit}) {label}: {why}")
            add("R10.1-b", "Drop points in valid deploy zones", errs, ok_detail=f"{len(notes)} drop point(s) valid")
    checks.append(VerifierCheck(rule_id="R3.2", title="Spells may be cast anywhere", status="pass",
                                detail=f"{sum(spell_counts.values())} spell cast(s); no deploy-zone check needed"))

    # R12.4 user rules are HARD
    viol = check_battle(plan, user_rules, cost_usd)
    add("R12.4", "User rules", [v.message for v in viol],
        ok_detail=f"{len([r for r in user_rules if r.enabled])} enabled rule(s) satisfied")

    return VerifierReport(passed=not any(c.status == "fail" for c in checks), checks=checks)
