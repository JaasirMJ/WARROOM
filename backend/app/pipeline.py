"""Battle pipeline (spec 8.11 + WARROOM_RULES 12.1).

Scout (before the run) -> Planner (Tactician) -> Verifier [HARD] -> Critic [SOFT + strategy]
-> Planner revises (answers every objection) -> ... max rounds from config (default 3)
-> Chief Reviewer -> dashboard -> human approve / override.
A plan with any HARD failure never reaches the user (R12.2-a): it is withheld from the report.
"""
from __future__ import annotations

from typing import Optional

from . import events, gameconfig, memory
from .agents import critic, reviewer, tactician, verifier
from .cost import BudgetExceeded
from .intake import check_intake
from .schemas import CriticVerdict, EventStatus, FinalReport
from .state import RunContext
from .validators.army import validate_army, validate_plan_against_army


def max_rounds() -> int:
    return max(1, int(gameconfig.get("battle", "max_critique_rounds", default=3)))



def _needs_info(ctx: RunContext, questions: list[str]) -> FinalReport:
    return FinalReport(status="needs_info", missing_info=questions, cost=ctx.tracker.summary(), mode=ctx.mode,
                       stop_reason="needs_info: " + questions[0],
                       explanation="More information is needed before planning: " + questions[0])


def _budget_report(ctx: RunContext, exc: BudgetExceeded) -> FinalReport:
    events.emit(ctx.run_id, "reviewer", "failed", f"Budget stop: {exc.reason}", {"cost": ctx.tracker.summary().model_dump()})
    hard_ok = ctx.verifier is not None and ctx.verifier.passed
    return FinalReport(
        status="budget_exceeded", plan=ctx.plan if hard_ok else None, cost=ctx.tracker.summary(), mode=ctx.mode,
        verifier=ctx.verifier, objections=ctx.objections, rounds_used=ctx.rounds,
        stop_reason=f"budget: {exc.reason}",
        explanation=f"The run stopped before an LLM call that could exceed the budget ({exc.reason}). "
                    "Confirm to continue with a raised cap.",
        risks=["Run stopped by the per-run budget"])


def planning_loop(ctx: RunContext, feedback: Optional[list[str]] = None) -> None:
    ctx.verdict, ctx.verifier = None, None
    past = memory.similar(ctx.army.town_hall, ctx.base, exclude=ctx.run_id)
    previous = list(ctx.objections) if feedback else []
    assert ctx.army_result is not None, "validate_army runs before planning"
    rounds = max_rounds()
    for attempt in range(rounds):
        ctx.attempts += 1
        ctx.rounds = attempt + 1
        plan = tactician.run(ctx.base, ctx.army, feedback, ctx.tracker, ctx.mode, past, previous)
        ctx.plan = plan
        replies = len(plan.objection_responses)
        events.emit(ctx.run_id, "tactician", "completed",
                    f"Round {attempt + 1}: {plan.summary}" + (f" ({replies} objection(s) answered)" if replies else ""),
                    {"plan": plan.model_dump()})
        ctx.plan_result = validate_plan_against_army(plan, ctx.army)
        ctx.verifier = verifier.verify(ctx.base, ctx.army, plan, ctx.army_result, ctx.mode, ctx.user_rules,
                                       ctx.tracker.summary().usd)
        fails = ctx.verifier.failures
        events.emit(ctx.run_id, "verifier", "passed" if not fails else "failed",
                    f"{sum(c.status == 'pass' for c in ctx.verifier.checks)} HARD checks passed, {len(fails)} failed",
                    {"checks": [c.model_dump() for c in ctx.verifier.checks]})
        if fails:
            feedback = [f"[{c.rule_id}] {c.title}: {c.detail}" for c in fails]
            previous = []
            continue
        ctx.verdict = critic.run(ctx.base, ctx.army, plan, ctx.tracker, past, previous)
        ctx.objections = ctx.verdict.objections
        if ctx.verdict.approved:
            events.emit(ctx.run_id, "critic", "passed",
                        f"Critic approved (score {ctx.verdict.score}; {len(ctx.objections)} minor objection(s) noted)",
                        ctx.verdict.model_dump())
            break
        status: EventStatus = "revision_requested" if attempt < rounds - 1 else "failed"
        events.emit(ctx.run_id, "critic", status,
                    f"{sum(o.severity == 'major' for o in ctx.objections)} major objection(s), score {ctx.verdict.score}",
                    ctx.verdict.model_dump())
        feedback = [f"[{o.id}] {o.reason} -> {o.required_change}" for o in ctx.objections]
        previous = list(ctx.objections)
    if ctx.verdict is None:
        ctx.verdict = CriticVerdict(approved=False, issues=[f"[{c.rule_id}] {c.detail}" for c in ctx.verifier.failures]
                                    if ctx.verifier else ["No valid plan was produced"])


def finish(ctx: RunContext) -> FinalReport:
    assert ctx.army_result is not None
    report = reviewer.review(ctx.run_id, ctx.base, ctx.army_result, ctx.plan, ctx.plan_result, ctx.verdict,
                             ctx.verifier, ctx.user_rules, ctx.tracker, mode=ctx.mode, rounds=ctx.rounds,
                             objections=ctx.objections)
    report.similar_past_runs = memory.similar(ctx.army.town_hall, ctx.base, exclude=ctx.run_id)
    events.emit(ctx.run_id, "reviewer", "passed" if report.status == "approved" else "failed",
                f"Final status: {report.status} ({report.stop_reason})", {"report": report.model_dump(exclude={"plan"})})
    memory.save_run(ctx, report)
    return report


def run_battle(ctx: RunContext, feedback: Optional[list[str]] = None) -> FinalReport:
    try:
        questions = check_intake(ctx.army, ctx.base)
        if questions:
            events.emit(ctx.run_id, "intake", "failed", questions[0], {"questions": questions})
            return _needs_info(ctx, questions)
        events.emit(ctx.run_id, "intake", "passed", "Army and image present")
        if not ctx.base.image_ok or not ctx.base.detections:
            q = ctx.base.missing_info or ["No buildings available. Upload a clearer image or tag buildings manually."]
            return _needs_info(ctx, q)
        ctx.army_result = validate_army(ctx.army)
        if not ctx.army_result.passed:
            events.emit(ctx.run_id, "validator", "failed", "Army failed validation", {"errors": ctx.army_result.errors})
            ctx.plan, ctx.plan_result, ctx.verdict = None, None, None
            return FinalReport(status="rejected", risks=ctx.army_result.errors, cost=ctx.tracker.summary(), mode=ctx.mode,
                               hard_failures=ctx.army_result.errors, stop_reason="hard_rule_failure: army (R2.1)",
                               explanation="The army failed validation: " + "; ".join(ctx.army_result.errors),
                               validation_provisional=ctx.army_result.provisional, labels=["recommended"])
        events.emit(ctx.run_id, "validator", "passed",
                    "Army valid" + (" (provisional: unverified game data)" if ctx.army_result.provisional else ""))
        planning_loop(ctx, feedback)
        return finish(ctx)
    except BudgetExceeded as exc:
        return _budget_report(ctx, exc)


def recheck(ctx: RunContext) -> FinalReport:
    """Verifier + Critic + Reviewer on the current plan (rerun_critic, edit_drop)."""
    try:
        if ctx.army_result is None:
            ctx.army_result = validate_army(ctx.army)
        plan = ctx.plan
        assert plan is not None, "recheck needs a plan (service checks this)"
        ctx.plan_result = validate_plan_against_army(plan, ctx.army)
        ctx.verifier = verifier.verify(ctx.base, ctx.army, plan, ctx.army_result, ctx.mode, ctx.user_rules,
                                       ctx.tracker.summary().usd)
        events.emit(ctx.run_id, "verifier", "passed" if ctx.verifier.passed else "failed",
                    f"Re-check: {len(ctx.verifier.failures)} HARD failure(s)", {"checks": [c.model_dump() for c in ctx.verifier.checks]})
        if ctx.verifier.passed:
            past = memory.similar(ctx.army.town_hall, ctx.base, exclude=ctx.run_id)
            ctx.verdict = critic.run(ctx.base, ctx.army, plan, ctx.tracker, past)
            ctx.objections = ctx.verdict.objections
            events.emit(ctx.run_id, "critic", "passed" if ctx.verdict.approved else "failed",
                        f"Critic re-run on the current plan (score {ctx.verdict.score})", ctx.verdict.model_dump())
        return finish(ctx)
    except BudgetExceeded as exc:
        return _budget_report(ctx, exc)



def reject_and_replan(ctx: RunContext, reason: str) -> FinalReport:
    try:
        if ctx.army_result is None:
            ctx.army_result = validate_army(ctx.army)
        ctx.objections = []
        planning_loop(ctx, [f"The user rejected the previous plan: {reason}"])
        return finish(ctx)
    except BudgetExceeded as exc:
        return _budget_report(ctx, exc)
