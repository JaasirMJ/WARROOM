"""Chief Reviewer (spec 8.7). Approval and confidence are computed in code."""
from __future__ import annotations

import logging
from typing import Optional

from .. import config, gamedata
from ..constants import THREAT_TYPES
from ..cost import CostTracker
from ..llm import call_and_validate
from ..prompts import EXPLAIN_SYSTEM
from ..schemas import (AttackPlan, BaseMap, CriticVerdict, FinalReport, ReportStatus, RuleViolation,
                       ValidatorResult)

log = logging.getLogger(__name__)
PROVISIONAL_LABEL = "provisional: unverified game data"
FORBIDDEN_WORDS = ("guarantee",)


def compute_confidence(base: BaseMap, plan: Optional[AttackPlan], verdict: Optional[CriticVerdict]) -> float:
    if plan is None:
        return 0.0
    by_id = {d.id: d for d in base.detections}
    refs = [by_id[t] for t in plan.priority_targets if t in by_id]
    if not refs:
        conf = 0.0
    else:
        conf = sum(d.confidence for d in refs) / len(refs)
        if any(d.status == "estimated" for d in refs):
            conf *= 0.8
    if verdict is None or not verdict.approved:
        conf *= 0.7
    return round(conf, 4)


def template_explanation(status: str, plan: Optional[AttackPlan], verdict: Optional[CriticVerdict],
                         violations: list[RuleViolation], provisional: bool) -> str:
    if plan is None:
        return "No plan was produced."
    head = {"approved": "Recommended plan (not a promise of a win).",
            "rejected": "This plan was not approved; review the risks before using it."}.get(status, "")
    parts = [head, plan.summary, f"Entry: {plan.entry.label}."]
    if verdict and not verdict.approved and verdict.issues:
        parts.append(f"Critic concerns: {'; '.join(verdict.issues[:3])}.")
    if violations:
        parts.append(f"Rule violations: {'; '.join(v.message for v in violations)}.")
    if provisional:
        parts.append("Army checked against unverified game data (provisional).")
    return " ".join(p for p in parts if p)


def _clean(text: str) -> str:
    return text if not any(w in text.lower() for w in FORBIDDEN_WORDS) else ""


def review(run_id: str, base: BaseMap, army_result: ValidatorResult, plan: Optional[AttackPlan],
           plan_result: Optional[ValidatorResult], verdict: Optional[CriticVerdict], verifier_report=None,
           user_rules=None, tracker: Optional[CostTracker] = None, mode: str = "war", rounds: int = 0,
           objections=None, violations: Optional[list[RuleViolation]] = None) -> FinalReport:
    from ..rules import check_battle
    tracker = tracker or CostTracker()
    if violations is None:
        violations = check_battle(plan, user_rules or [], tracker.summary().usd) if plan else []
    hard_ok = verifier_report is None or verifier_report.passed
    approved = (army_result.passed and plan_result is not None and plan_result.passed and hard_ok
                and verdict is not None and verdict.approved and not violations)
    status: ReportStatus = "approved" if approved else "rejected"
    hard_failures = [f"[{c.rule_id}] {c.title}: {c.detail}" for c in (verifier_report.failures if verifier_report else [])]
    if approved:
        stop_reason = f"approved after {rounds} round(s)"
    elif not hard_ok:
        stop_reason = f"hard_rule_failure after {rounds} round(s): plan withheld (R12.2-a)"
    elif violations:
        stop_reason = "user_rule_violation"
    else:
        stop_reason = f"max_rounds: Critic not satisfied after {rounds} round(s)"
    shown_plan = plan if hard_ok else None          # R12.2-a: a HARD failure never reaches the user
    risks: list[str] = list(plan.risks if plan and hard_ok else [])
    if verdict and hard_ok:
        risks += [o.reason for o in (verdict.objections or [])] or verdict.issues
    risks += [v.message for v in violations] + hard_failures
    unknown_threats = sum(1 for d in base.detections if d.type in THREAT_TYPES and d.status == "unknown")
    if unknown_threats:
        risks.append(f"{unknown_threats} threat detection(s) have unknown type; verify them on the image")
    if shown_plan:
        risks.append("Hidden Teslas and traps cannot be seen in a screenshot (R3.5-c)")
    gd = gamedata.info()
    provisional = army_result.provisional
    labels = ["recommended"]
    if provisional:
        labels.append(PROVISIONAL_LABEL)
        risks.append("Army checked against unverified game data")
    explanation = template_explanation(status, shown_plan, verdict, violations, provisional)
    if not hard_ok:
        explanation = (f"No plan is shown: the last draft still broke {len(hard_failures)} HARD rule(s) after "
                       f"{rounds} round(s). " + "; ".join(hard_failures[:3]))
    s_ = config.settings()
    if s_.llm_provider != "mock" and shown_plan is not None:
        try:
            text = call_and_validate("explain", lambda d: str(d["text"]), system=EXPLAIN_SYSTEM,
                                     user=f"FACTS:\n{explanation}\nRisks: {risks}", tracker=tracker,
                                     tool_schema={"type": "object", "properties": {"text": {"type": "string"}},
                                                  "required": ["text"]})
            explanation = _clean(text) or explanation
        except Exception as exc:   # BudgetExceeded or any error -> template (CO-06)
            log.info("Reviewer explanation fell back to template: %s", exc.__class__.__name__)
    return FinalReport(
        status=status, plan=shown_plan, confidence=compute_confidence(base, shown_plan, verdict),
        risks=list(dict.fromkeys(risks)),
        missing_info=list(dict.fromkeys((shown_plan.missing_info if shown_plan else []) + base.missing_info)),
        rule_violations=violations, cost=tracker.summary(), explanation=explanation, labels=labels,
        game_data_verified=gd["verified"], game_data_version=gd["version"], validation_provisional=provisional,
        mode=mode, verifier=verifier_report, objections=list(objections or (verdict.objections if verdict else [])),
        critic_score=verdict.score if verdict else None, rounds_used=rounds, stop_reason=stop_reason,
        hard_failures=hard_failures,
    )
