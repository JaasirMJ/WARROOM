"""Tactician agent (spec 8.7)."""
from __future__ import annotations

from typing import Optional

from .. import gameconfig
from ..cost import CostTracker
from ..grid import Grid
from ..llm import call_and_validate
from ..prompts import TACTICIAN_SYSTEM
from ..schemas import ArmyInput, AttackPlan, BaseMap


def border_points(base: BaseMap, k: int = 12) -> list[dict]:
    """Image points on the outer border strip (always-valid deploy tiles, RULES 3.1)."""
    if base.grid is None:
        return []
    try:
        g = Grid(base.grid)
    except ValueError:
        return []
    n, pts = g.n, []
    for i in range(k):
        t = (i + 0.5) / k * n
        for u, v, side in ((t, 0.5, "north-east"), (n - 0.5, t, "south-east"), (t, n - 0.5, "south-west"), (0.5, t, "north-west")):
            p = g.to_image(u, v)
            pts.append({"x": round(p.x, 4), "y": round(p.y, 4), "edge": side})
    return pts


def build_user(base: BaseMap, army: ArmyInput, feedback: Optional[list[str]], mode: str = "war",
               past_runs: Optional[list[dict]] = None, objections: Optional[list] = None) -> str:
    constants = {"timer_seconds": gameconfig.timer_seconds(), "troop_targets": gameconfig.get("troop_targets"),
                 "defense_profiles": gameconfig.get("defense_profiles"), "air_units": gameconfig.get("air_units")}
    if mode in ("ranked", "legend"):
        constants["ranked_battle_modifiers"] = gameconfig.get("ranked_battle_modifiers", default={})
    parts = [f"BATTLE MODE: {mode}", f"BASE MAP:\n{base.model_dump_json()}", f"ARMY:\n{army.model_dump_json()}",
             f"GAME CONSTANTS (unverified template unless marked verified):\n{constants}",
             f"SUGGESTED DEPLOY POINTS (outer border strip):\n{border_points(base)}"]
    if past_runs:
        parts.append(f"PAST RUNS on bases with similar defense counts:\n{past_runs}")
    if objections:
        parts.append("OBJECTIONS to answer:\n" + "\n".join(f"- {o.id} [{o.rule_id}] {o.reason}" for o in objections))
    if feedback:
        parts.append("FEEDBACK:\n" + "\n".join(f"- {f}" for f in feedback))
    return "\n\n".join(parts)


def run(base: BaseMap, army: ArmyInput, feedback: Optional[list[str]], tracker: CostTracker, mode: str = "war",
        past_runs: Optional[list[dict]] = None, objections: Optional[list] = None) -> AttackPlan:
    return call_and_validate(
        "tactician", AttackPlan.model_validate,
        system=TACTICIAN_SYSTEM, user=build_user(base, army, feedback, mode, past_runs, objections), tracker=tracker,
        tool_schema=AttackPlan.model_json_schema(),
        mock_context={"base": base, "army": army, "feedback": feedback, "mode": mode, "objections": objections or []},
    )

