"""Endpoint logic for the WARROOM_RULES additions (live calls, memory, catalog, grid overlay,
layout, loot, war score, Clash of Clans API). Framework-free like service.py."""
from __future__ import annotations

from typing import Callable, Optional

from . import coc_api, coc_sync, events, gameconfig, layout, live, loot, memory, rules_catalog, war
from .errors import ApiError
from .grid import Grid, blocked_tiles, deploy_check, footprints
from .schemas import (AttackPlan, BaseMap, HistoryItem, LayoutCheckRequest, LayoutCheckResponse, LiveCallResponse,
                      LayoutSlot, LiveStateRequest, LootRequest, LootResponse, OkResponse, OutcomeRequest, WarScoreRequest,
                      WarScoreResponse, WarState)
from .service import _get_run


def run_live_call(run_id: str, st: LiveStateRequest) -> LiveCallResponse:
    ctx = _get_run(run_id)
    if ctx.report is None or ctx.report.plan is None:
        raise ApiError(409, "This run has no approved-for-display plan with live calls")
    res = live.evaluate(ctx.report.plan, st)
    events.emit(run_id, "live_call", "info", " | ".join(res.advice), {"state": st.model_dump(), "result": res.model_dump()})
    return res


def run_outcome(run_id: str, req: OutcomeRequest) -> OkResponse:
    if not memory.set_outcome(run_id, req.text, req.stars, req.destruction, req.what_failed):
        raise ApiError(404, "Run not found in memory")
    return OkResponse()


def history() -> list[HistoryItem]:
    return memory.history()


def similar_runs(run_id: str) -> list:
    ctx = _get_run(run_id)
    return memory.similar(ctx.army.town_hall, ctx.base, exclude=run_id)


def rules_catalog_list() -> list[dict]:
    return rules_catalog.catalog()


def game_constants() -> dict:
    return gameconfig.load()


def grid_overlay(base: BaseMap, plan: Optional[AttackPlan] = None) -> dict:
    """Tile-space data for the dashboard: grid transform, footprints, no-deploy tiles, defense ranges, drop validity."""
    if base.grid is None:
        raise ApiError(409, "No grid calibration; click the village's 4 corners first")
    try:
        g = Grid(base.grid)
    except ValueError as exc:
        raise ApiError(422, str(exc))
    fps = footprints(base, g)
    profiles = gameconfig.get("defense_profiles", default={}) or {}
    ranges = []
    for f in fps:
        p = profiles.get(f.type)
        if p:
            ranges.append({"id": f.id, "type": f.type, "cx": f.x + f.w / 2, "cy": f.y + f.h / 2,
                           "range_max": p.get("range_max", 0), "range_min": p.get("range_min", 0), "targets": p.get("targets")})
    drops = []
    if plan is not None:
        for pi, ph in enumerate(plan.phases):
            for di, d in enumerate(ph.drops):
                ok, why = deploy_check(g, fps, d.at)
                drops.append({"phase": pi, "drop": di, "valid": ok, "reason": why})
    return {"n": g.n, "matrix": g.svg_matrix(), "footprints": [f.__dict__ for f in fps],
            "blocked": blocked_tiles(g, fps), "ranges": ranges, "drops": drops,
            "spell_radius": gameconfig.get("spell_radius_tiles", default={}), "constants": gameconfig.info()}


def layout_check(req: LayoutCheckRequest) -> LayoutCheckResponse:
    return layout.check(req)


def layout_check_base(base: BaseMap, town_hall: Optional[int], slot: LayoutSlot, war_state: WarState,
                      farming: bool) -> LayoutCheckResponse:
    try:
        return layout.check(layout.from_base(base, town_hall, slot, war_state, farming))
    except ValueError as exc:
        raise ApiError(409, str(exc))


def loot_estimate(req: LootRequest) -> LootResponse:
    return loot.estimate(req)


def war_score(req: WarScoreRequest) -> WarScoreResponse:
    return war.score(req)


def coc(kind: str, tag: str) -> dict:
    try:
        lookups: dict[str, Callable[[str], dict]] = {
            "player": coc_api.player, "war": coc_api.current_war, "cwl": coc_api.cwl_state,
            "army": coc_sync.army_fill, "village": coc_sync.village_fill, "roster": coc_sync.war_roster}
        if kind not in lookups:
            raise ApiError(404, f"Unknown lookup '{kind}' (use one of: {', '.join(lookups)})")
        return lookups[kind](tag)
    except coc_api.CocApiError as exc:
        # a Supercell rate limit is not WARROOM's "too many runs" (429): report it as the upstream being busy
        raise ApiError(503 if exc.status == 429 else exc.status, exc.message)
