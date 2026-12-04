"""Critic agent (spec 8.7, WARROOM_RULES 12.1-12.2): scores SOFT rules and strategy.

Every objection cites a rule id from the catalog or a past run (MEM). Deterministic checks run in
code; the LLM review judges whether responses are meaningful. Either can block approval with a
"major" objection. The Planner must answer every objection of the previous round (fixed or
justified); unanswered objections are themselves major objections (R12.2-c).

Limit: deterministic checks prove structure, not tactical soundness.
"""
from __future__ import annotations

from collections import Counter
from typing import Optional

from .. import gameconfig
from ..constants import THREAT_TYPES
from ..cost import CostTracker
from ..llm import call_and_validate
from ..prompts import CRITIC_SYSTEM
from ..rules_catalog import catalog
from ..schemas import ArmyInput, AttackPlan, BaseMap, CriticVerdict, Objection, ThreatResponse

RULE_IDS = {r["id"] for r in catalog()}


def _txt(plan: AttackPlan) -> str:
    parts = [plan.summary, plan.funnel, plan.star_reasoning, " ".join(plan.assumptions)]
    parts += [s.action for s in plan.deployment] + [ph.name for ph in plan.phases]
    parts += [t.response + " " + t.explanation for t in plan.threat_responses]
    parts += [s.trigger for ph in plan.phases for s in ph.spells]
    return " ".join(parts).lower()


def rule_objections(base: BaseMap, plan: AttackPlan, past_runs: Optional[list[dict]] = None,
                    previous: Optional[list[Objection]] = None) -> list[Objection]:
    out: list[Objection] = []

    def obj(rule_id, key, severity, reason, change, past=None):
        out.append(Objection(id=f"{rule_id}:{key}", rule_id=rule_id, severity=severity, reason=reason,
                             required_change=change, past_run_id=past))

    orders = {s.order for s in plan.deployment}
    by_id: dict[str, ThreatResponse] = {}
    for resp in plan.threat_responses:
        by_id.setdefault(resp.detection_id, resp)
    # W-THREAT (spec 8.7 rule 1)
    for d in base.detections:
        if d.type not in THREAT_TYPES or d.status == "unknown":
            continue
        tr: Optional[ThreatResponse] = by_id.get(d.id)
        if tr is None:
            missing = "no threat_response"
        elif not tr.response.strip():
            missing = "an empty response"
        elif not tr.deployment_orders:
            missing = "no deployment steps"
        elif any(o not in orders for o in tr.deployment_orders):
            missing = f"deployment orders {[o for o in tr.deployment_orders if o not in orders]} that are not in the plan"
        else:
            continue
        obj("W-THREAT", d.id, "major", f"Threat {d.id} ({d.type}) is not addressed: {missing}",
            f"Add a concrete threat_response for {d.id} ({d.type}) linked to existing deployment steps")
    for did, n in Counter(t.detection_id for t in plan.threat_responses).items():
        if n > 1:
            obj("W-THREAT", f"dup-{did}", "major", f"{n} threat_responses for {did}", f"Merge the threat_responses for {did}")
    # W-PLAN structure (spec 8.7 rule 2)
    if not plan.entry.label.strip():
        obj("W-PLAN", "entry", "major", "Entry point has no label", "Label the entry point")
    if not plan.funnel.strip() or not plan.funnel_points:
        obj("W-PLAN", "funnel", "major", "Funnel description or funnel points missing", "Describe the funnel and give funnel_points")
    if not plan.deployment:
        obj("W-PLAN", "deployment", "major", "Deployment is empty", "Add deployment steps")
    # W-TRAP (product rule 6)
    for i, z in enumerate(plan.possible_trap_zones):
        if "possible" not in z.label.lower() and "uncertain" not in z.label.lower():
            obj("W-TRAP", str(i + 1), "major", f"Trap zone {i + 1} label must say 'possible' or 'uncertain'",
                f"Relabel trap zone {i + 1}")
    # R10.1-d references
    known = {d.id for d in base.detections}
    for rid in set(plan.priority_targets + [t.detection_id for t in plan.threat_responses]
                   + [s.target_id for s in plan.deployment if s.target_id]):
        if rid not in known:
            obj("R10.1-d", rid, "major", f"Plan references unknown detection id '{rid}'", f"Remove or fix '{rid}'")

    text = _txt(plan)
    live = [d for d in base.detections if d.status != "unknown"]
    # R3.5-b targets: air army vs air sweeper
    air_units = set(gameconfig.get("air_units", default=[]) or [])
    if any(u in air_units for u in plan.troops_used) and any(d.type == "air_sweeper" for d in live):
        sweepers = [d.id for d in live if d.type == "air_sweeper"]
        if not any(s in text or s in plan.priority_targets for s in sweepers) and "sweeper" not in text:
            obj("R3.5-b", "air_sweeper", "minor", "Air troops are used but the Air Sweeper (air-only push) is not addressed",
                "Say how air units approach or remove the Air Sweeper")
    # R3.5-d inferno mode
    if any(d.type == "inferno_tower" for d in live) and "single" not in text and "multi" not in text:
        obj("R3.5-d", "inferno_mode", "minor", "Inferno Tower mode (single vs multi) is not stated; it changes tank vs swarm choice",
            "State the assumed Inferno mode in assumptions or star_reasoning")
    # R3.5-e CC lure
    cc = [d.id for d in live if d.type == "clan_castle"] + [d.id for d in base.detections if d.type == "clan_castle"]
    if cc and "lure" not in text and not any(s.target_id in cc for s in plan.deployment):
        obj("R3.5-e", "cc_lure", "minor", "The Clan Castle can trigger defending troops but the plan has no CC lure",
            "Add a CC lure step or justify skipping it")
    # R5.1 star goal reasoning
    if not plan.star_reasoning.strip():
        obj("R5.1", "star_reasoning", "minor", f"Star goal {plan.star_goal} has no reasoning", "Explain the star goal")
    # R10.2 live calls
    if not plan.live_calls:
        obj("R10.2", "live_calls", "minor", "No live raid calls (checkpoints) in the plan", "Add live_calls checkpoints")
    # R12.3 memory: a similar past base where the same entry or style did badly
    for past in past_runs or []:
        bad = (past.get("stars") is not None and past["stars"] <= 1) or past.get("what_failed")
        same = ((past.get("entry_label") or "").strip().lower() == plan.entry.label.strip().lower()
                or (past.get("attack_style") and past.get("attack_style") == plan.attack_style))
        if bad and same:
            obj("R12.3", past["run_id"][:8], "major",
                f"Past run {past['run_id'][:8]} on a base with similar defense counts used the same "
                f"{'entry' if (past.get('entry_label') or '').lower() == plan.entry.label.lower() else 'attack style'}: "
                f"{past.get('outcome') or 'poor result'}",
                "Change the approach or justify why it will work this time", past=past["run_id"])
    # R12.2-c previous objections must be answered
    answered = {r.objection_id: r for r in plan.objection_responses}
    for p in previous or []:
        if p.id not in answered:
            obj("R12.2-c", p.id, "major", f"Objection {p.id} from the previous round was not answered",
                "Add an objection_response (fixed or justified) for it")
    # Justified (not fixed) past-run objections are accepted as minor; structural ones cannot be justified away.
    for o in out:
        r = answered.get(o.id)
        if r and r.action == "justified" and o.rule_id in ("R12.3", "R3.5-b", "R3.5-d", "R3.5-e", "R5.1", "R10.2"):
            o.severity = "minor"
            o.reason += f" (justified by planner: {r.note})"
    return out


def score(objections: list[Objection]) -> int:
    return max(0, 100 - 25 * sum(o.severity == "major" for o in objections) - 8 * sum(o.severity == "minor" for o in objections))


def rule_check(base: BaseMap, plan: AttackPlan, past_runs=None, previous=None) -> CriticVerdict:
    """Deterministic part only (kept for tests and the rerun path)."""
    objs = rule_objections(base, plan, past_runs, previous)
    major = [o for o in objs if o.severity == "major"]
    return CriticVerdict(approved=not major,
                         unaddressed_threats=[o.id.split(":", 1)[1] for o in objs if o.rule_id == "W-THREAT"
                                              and not o.id.split(":", 1)[1].startswith("dup-")],
                         issues=[o.reason for o in objs], required_changes=[o.required_change for o in objs],
                         objections=objs, score=score(objs))


def _parse_llm(data: dict, past_ids: set[str]) -> CriticVerdict:
    v = CriticVerdict.model_validate(data)
    bad = [o.id for o in v.objections if not (o.rule_id in RULE_IDS or (o.rule_id == "MEM" and o.past_run_id in past_ids))]
    if bad:   # R12.2-b: every objection must cite a rule id or a past run -> invalid output, retried once
        raise ValueError(f"objections {bad} do not cite a valid rule id from the catalog or a past run id")
    return v


def run(base: BaseMap, army: ArmyInput, plan: AttackPlan, tracker: CostTracker,
        past_runs: Optional[list[dict]] = None, previous: Optional[list[Objection]] = None) -> CriticVerdict:
    rules = rule_check(base, plan, past_runs, previous)
    past_ids = {p["run_id"] for p in past_runs or []}
    user = (f"BASE MAP:\n{base.model_dump_json()}\n\nARMY:\n{army.model_dump_json()}\n\nPLAN:\n{plan.model_dump_json()}\n\n"
            f"RULE IDS YOU MAY CITE: {sorted(RULE_IDS)}\nPAST RUNS (cite as rule_id MEM + past_run_id): {past_runs or []}")
    llm = call_and_validate("critic", lambda d: _parse_llm(d, past_ids), system=CRITIC_SYSTEM, user=user,
                            tracker=tracker, tool_schema=CriticVerdict.model_json_schema(),
                            mock_context={"base": base, "plan": plan})
    objs = rules.objections + llm.objections
    for i, issue in enumerate(llm.issues):     # free-text LLM issues are kept as cited LLM-review objections
        if not any(issue == o.reason for o in objs):
            objs.append(Objection(id=f"W-THREAT:llm-{i + 1}", rule_id="W-THREAT", severity="major" if not llm.approved else "minor",
                                  reason=issue, required_change=llm.required_changes[i] if i < len(llm.required_changes) else ""))
    major = any(o.severity == "major" for o in objs)
    return CriticVerdict(
        approved=llm.approved and not major,
        unaddressed_threats=list(dict.fromkeys(rules.unaddressed_threats + llm.unaddressed_threats)),
        issues=[o.reason for o in objs], required_changes=[o.required_change for o in objs if o.required_change],
        objections=objs, score=score(objs),
    )

