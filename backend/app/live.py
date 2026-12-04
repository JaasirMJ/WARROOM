"""Live raid calls (WARROOM_RULES 10.2). Advisory only.

The player starts the 3:00 timer when the battle starts and reports the state by tapping
(destruction %, Town Hall alive, hero HP, which key defenses still stand). The plan's live_calls
are evaluated in code at their checkpoints. No screen capture, no input automation.
"""
from __future__ import annotations

from . import gameconfig
from .schemas import AttackPlan, LiveCallResponse, LiveCallResult, LiveStateRequest


def secs(t: str) -> int:
    m, s = t.split(":")
    return int(m) * 60 + int(s)


def stars(destruction: float, th_alive: bool) -> int:
    first = float(gameconfig.get("stars", "first_star_destruction_pct", default=50))
    full = float(gameconfig.get("stars", "full_destruction_pct", default=100))
    return int(destruction >= first) + int(not th_alive) + int(destruction >= full)


def _cmp(op: str, a, b) -> bool:
    if op == "lt":
        return a < b
    if op == "gt":
        return a > b
    return a == b


def evaluate(plan: AttackPlan, state: LiveStateRequest) -> LiveCallResponse:
    elapsed = secs(state.elapsed)
    timer = gameconfig.timer_seconds()
    now_stars = state.stars if state.stars is not None else stars(state.destruction, state.th_alive)
    out, advice = [], []
    for lc in sorted(plan.live_calls, key=lambda c: secs(c.at)):
        due = elapsed >= secs(lc.at)
        if lc.metric == "destruction":
            actual = state.destruction
            cond = _cmp(lc.op, actual, float(lc.value))
            why = f"destruction {actual:.0f}% {lc.op} {lc.value}"
        elif lc.metric == "th_alive":
            actual = state.th_alive
            cond = actual == bool(lc.value)
            why = f"Town Hall {'alive' if actual else 'destroyed'}"
        elif lc.metric == "stars":
            actual = now_stars
            cond = _cmp(lc.op, actual, float(lc.value))
            why = f"{actual} star(s) {lc.op} {lc.value}"
        elif lc.metric == "hero_hp":
            hp = state.hero_hp.get(lc.hero or "", None)
            cond = hp is not None and _cmp(lc.op, hp, float(lc.value))
            why = f"{lc.hero} HP {'unknown' if hp is None else f'{hp:.0f}%'} {lc.op} {lc.value}"
        else:  # defense_alive
            alive = (lc.target_id or "") in state.defenses_alive
            cond = alive == bool(lc.value)
            why = f"{lc.target_id} {'standing' if alive else 'destroyed'}"
        fired = due and cond
        out.append(LiveCallResult(at=lc.at, fired=fired, due=due, then=lc.then, reason=why))
        if fired:
            advice.append(f"{lc.at}: {lc.then} ({why})")
    if not advice and elapsed < timer:
        advice.append("Stay on plan; no checkpoint condition is met yet.")
    return LiveCallResponse(elapsed_s=elapsed, remaining_s=max(0, timer - elapsed), stars_now=now_stars,
                            calls=out, advice=advice)
