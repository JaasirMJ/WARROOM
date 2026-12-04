"""Army and strategy advisor (added after spec v2; DECISIONS D-17).

The LLM proposes (a) other ways to attack with the CURRENT army and (b) alternative troop sets.
Code then checks every suggestion; nothing is taken on trust:
- strategies must not use more of anything than the army has (validate_plan_against_army rules);
- alternative armies are validated with validate_army using the SAME Town Hall, capacities,
  heroes and Clan Castle as the player's army (unknown troops, Town Hall unlocks, capacity);
- counters must reference real detection ids.
Ranking = valid first, then threat coverage. No simulation exists, so no "better" claim is made
beyond these checks; outputs are labeled "suggested" and "not simulated".
"""
from __future__ import annotations

import json

from .. import gamedata
from ..constants import THREAT_TYPES
from ..cost import CostTracker
from ..llm import call_and_validate
from ..prompts import ADVISOR_SYSTEM
from ..schemas import (AdviceReport, ArmyInput, AttackPlan, BaseMap, CheckedArmy, CheckedStrategy,
                       DeploymentStep, EntryPoint, Point, RawAdvice)
from ..validators.army import validate_army, validate_plan_against_army


def available_for(th: int) -> tuple[dict, dict]:
    troops = {k: v for k, v in gamedata.troops().items() if int(v.get("min_th", 0)) <= th}
    spells = {k: v for k, v in gamedata.spells().items() if int(v.get("min_th", 0)) <= th}
    return troops, spells


def _space(counts: dict, data: dict) -> int:
    return sum(int(data.get(k, {}).get("space", 0)) * int(n) for k, n in counts.items())


def _coverage(counters: list[str], threat_ids: set[str]) -> int:
    return len(set(counters) & threat_ids)


def _ref_errors(counters: list[str], known: set[str]) -> list[str]:
    return [f"Counter references unknown detection id '{c}'" for c in counters if c not in known]


def check(base: BaseMap, army: ArmyInput, raw: RawAdvice) -> tuple[list[CheckedStrategy], list[CheckedArmy]]:
    known = {d.id for d in base.detections}
    threat_ids = {d.id for d in base.detections if d.type in THREAT_TYPES and d.status != "unknown"}
    troops_data, spells_data = gamedata.troops(), gamedata.spells()

    strategies: list[CheckedStrategy] = []
    for s in raw.strategies:
        probe = AttackPlan(summary=s.summary, entry=EntryPoint(point=Point(x=0.5, y=0.5), label=s.entry_label),
                           funnel="", deployment=[DeploymentStep(order=1, action="probe")],
                           troops_used=s.troops_used, spells_used=s.spells_used, heroes_used=s.heroes_used)
        res = validate_plan_against_army(probe, army)
        errors = res.errors + _ref_errors(s.counters, known)
        if not s.troops_used and not s.heroes_used:
            errors.append("Uses no troops or heroes")
        strategies.append(CheckedStrategy(**s.model_dump(), valid=not errors, errors=errors,
                                          threat_coverage=_coverage(s.counters, threat_ids)))

    current = (dict(army.troops), dict(army.spells))
    alts: list[CheckedArmy] = []
    seen: set[str] = set()
    for a in raw.alternative_armies:
        candidate = army.model_copy(update={"troops": dict(a.troops), "spells": dict(a.spells)})
        res = validate_army(candidate)
        # Only the main troop/spell pools changed; keep errors about those, not unrelated CC/hero issues.
        errors = [e for e in res.errors if not e.startswith(("Clan Castle", "Hero"))]
        errors += _ref_errors(a.counters, known)
        if not a.troops:
            errors.append("Suggests no troops")
        key = json.dumps([a.troops, a.spells], sort_keys=True)
        if (a.troops, a.spells) == current:
            errors.append("Same as your current army")
        elif key in seen:
            errors.append("Duplicate of another suggestion")
        seen.add(key)
        alts.append(CheckedArmy(**a.model_dump(), valid=not errors, errors=errors,
                                threat_coverage=_coverage(a.counters, threat_ids),
                                housing_used=_space(a.troops, troops_data),
                                spell_space_used=_space(a.spells, spells_data)))

    def rank(x):
        return (not x.valid, -x.threat_coverage, x.name)
    return sorted(strategies, key=rank), sorted(alts, key=rank)


def run(run_id: str, base: BaseMap, army: ArmyInput, plan: AttackPlan | None, tracker: CostTracker) -> AdviceReport:
    troops_av, spells_av = available_for(army.town_hall)
    user = "\n\n".join([
        f"BASE MAP:\n{base.model_dump_json()}",
        f"CURRENT ARMY:\n{army.model_dump_json()}",
        f"CURRENT PLAN SUMMARY:\n{plan.summary if plan else 'none'}",
        "AVAILABLE AT THIS TOWN HALL (name: housing space):\n"
        + json.dumps({"troops": {k: v.get('space') for k, v in troops_av.items()},
                      "spells": {k: v.get('space') for k, v in spells_av.items()}}),
    ])
    raw = call_and_validate("advisor", RawAdvice.model_validate, system=ADVISOR_SYSTEM, user=user,
                            tracker=tracker, tool_schema=RawAdvice.model_json_schema(),
                            mock_context={"base": base, "army": army, "available_troops": troops_av})
    strategies, alts = check(base, army, raw)
    gd = gamedata.info()
    labels = ["suggested", "not simulated"]
    assumptions = list(raw.assumptions)
    if not gd["verified"]:
        labels.append("provisional: unverified game data")
        assumptions.append("Alternative armies were checked against unverified game data")
    return AdviceReport(run_id=run_id, strategies=strategies, alternative_armies=alts,
                        threats_total=sum(1 for d in base.detections if d.type in THREAT_TYPES and d.status != "unknown"),
                        assumptions=assumptions, labels=labels, game_data_verified=gd["verified"],
                        cost=tracker.summary())
