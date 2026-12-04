"""Layout checks (WARROOM_RULES 8): HARD placement + slot rules, SOFT enhancement checks.

Geometry is on the tile grid; ranges come from config defense_profiles (template until verified).
Checks that need data that is not present (walls, traps, Town Hall limits) report not_checked with
the reason instead of guessing.
"""
from __future__ import annotations

import math
from typing import Optional

from . import gameconfig
from .grid import Grid, footprints
from .schemas import (BaseMap, BuildingCategory, LayoutBuilding, LayoutCheckRequest, LayoutCheckResponse, LayoutSlot,
                      VerifierCheck, WarState)

CATEGORY_FOR: dict[str, BuildingCategory] = {"town_hall": "townhall", "clan_castle": "clan_castle"}


def _center(b: LayoutBuilding) -> tuple[float, float]:
    return b.x + b.w / 2, b.y + b.h / 2


def _edge_dist(b: LayoutBuilding, n: int) -> float:
    return min(b.x, b.y, n - (b.x + b.w), n - (b.y + b.h))


def _seg_dist(p, a, b) -> float:
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def slot_info(slot: str, war_state: str) -> tuple[bool, str]:
    if slot in ("war", "cwl"):
        if war_state == "battle":
            return False, "Locked on Battle Day; edits apply to the next war's Preparation Day"
        return True, "Applies to this war if saved during Preparation Day"
    if slot == "ranked":
        return True, "Changes apply from the next tournament (next League Day in Legend I)"
    return True, "Applies to the next defense"


def check(req: LayoutCheckRequest) -> LayoutCheckResponse:
    n = gameconfig.grid_size()
    cfg = gameconfig.get("layout", default={}) or {}
    profiles = gameconfig.get("defense_profiles", default={}) or {}
    hard: list[VerifierCheck] = []
    soft: list[VerifierCheck] = []

    def add(lst, rid, title, errs, ok="ok", nc: Optional[str] = None):
        if nc:
            lst.append(VerifierCheck(rule_id=rid, title=title, status="not_checked", detail=nc))
        else:
            lst.append(VerifierCheck(rule_id=rid, title=title, status="fail" if errs else "pass",
                                     detail="; ".join(errs[:8]) + (f" (+{len(errs) - 8} more)" if len(errs) > 8 else "") if errs else ok))

    bs = req.buildings
    # ---------------- HARD 8.1
    add(hard, "R8.1", "All footprints inside the grid",
        [f"{b.id} at ({b.x},{b.y}) size {b.w}x{b.h} leaves the {n}x{n} grid" for b in bs if b.x + b.w > n or b.y + b.h > n])
    occ: dict[tuple[int, int], str] = {}
    overlaps = []
    for b in bs:
        for x in range(b.x, b.x + b.w):
            for y in range(b.y, b.y + b.h):
                if (x, y) in occ and occ[(x, y)] != b.id:
                    overlaps.append(f"{b.id} overlaps {occ[(x, y)]} at ({x},{y})")
                occ[(x, y)] = b.id
    add(hard, "R8.1", "No overlapping footprints", sorted(set(overlaps)))
    counts: dict[str, int] = {}
    for b in bs:
        counts[b.type] = counts.get(b.type, 0) + 1
    limits = (gameconfig.get("building_limits_by_th", default={}) or {}).get(str(req.town_hall or ""), {})
    if not limits:
        add(hard, "R8.1", "Building count per type <= Town Hall limit", [], nc="No building_limits_by_th for this Town Hall in config")
    else:
        add(hard, "R8.1", "Building count per type <= Town Hall limit",
            [f"{t}: {c} placed, TH{req.town_hall} limit {limits[t]}" for t, c in counts.items() if t in limits and c > int(limits[t])])
    if req.owned_counts:
        add(hard, "R8.1", "All owned buildings placed",
            [f"{t}: {counts.get(t, 0)} of {o} placed" for t, o in req.owned_counts.items() if counts.get(t, 0) < o])
    else:
        add(hard, "R8.1", "All owned buildings placed", [], nc="owned_counts not given")
    editable, applies = slot_info(req.slot, req.war_state)
    add(hard, "R8.2", f"Layout slot '{req.slot}' is editable now", [] if editable else [applies], ok=applies)

    # ---------------- SOFT 8.3
    real = [b for b in bs if b.category not in ("wall", "trap")]
    th = next((b for b in bs if b.category == "townhall"), None)
    defs = [b for b in bs if b.type in profiles and b.category in ("defense", "townhall", "clan_castle")]

    def covers(d: LayoutBuilding, pt, kind: str) -> bool:
        p = profiles[d.type]
        if d.category == "clan_castle" or (p.get("targets") not in ("both", kind)):
            return False
        dist = math.hypot(pt[0] - _center(d)[0], pt[1] - _center(d)[1])
        return float(p.get("range_min", 0)) <= dist <= float(p.get("range_max", 0))

    if th is None:
        add(soft, "R8.3-a", "Town Hall exposure", [], nc="No Town Hall in the layout")
    else:
        errs = []
        ed = _edge_dist(th, n)
        if ed <= float(cfg.get("th_exposed_max_edge_distance", 8)):
            errs.append(f"Town Hall is {ed:.0f} tiles from the edge (easy star)")
        if not any(covers(d, _center(th), "ground") for d in defs if d is not th):
            errs.append("No ground-targeting defense covers the Town Hall")
        add(soft, "R8.3-a", "Town Hall exposure", errs, ok=f"Town Hall {ed:.0f} tiles from the edge and covered")
    if not defs:
        add(soft, "R8.3-b", "Coverage gaps", [], nc="No defenses with a configured profile")
    else:
        tiles = [(x + 0.5, y + 0.5) for b in real for x in range(b.x, b.x + b.w) for y in range(b.y, b.y + b.h)]
        g = sum(any(covers(d, t, "ground") for d in defs) for t in tiles) / max(1, len(tiles)) * 100
        a = sum(any(covers(d, t, "air") for d in defs) for t in tiles) / max(1, len(tiles)) * 100
        need = float(cfg.get("coverage_min_pct", 80))
        errs = [f"ground coverage {g:.0f}% < {need:.0f}%"] * (g < need) + [f"air coverage {a:.0f}% < {need:.0f}%"] * (a < need)
        add(soft, "R8.3-b", "Coverage gaps", errs, ok=f"ground {g:.0f}%, air {a:.0f}% of building tiles covered")
    walls = [b for b in bs if b.category == "wall"]
    add(soft, "R8.3-c", "Core protection", [], nc="Needs wall tiles to judge funnels" if not walls else
        "Wall pathing analysis not implemented; review manually")
    ring = float(cfg.get("outside_ring_tiles", 6))
    outer = [b for b in real if _edge_dist(b, n) <= ring]
    pct = len(outer) / max(1, len(real)) * 100
    outside_msg = f"{len(outer)}/{len(real)} buildings ({pct:.0f}%) are within {ring:.0f} tiles of the edge"
    add(soft, "R8.3-d", "50% from outside", [outside_msg] if pct >= 50 else [],
        ok=f"{pct:.0f}% of buildings in the outer ring")
    storages = [b for b in bs if b.category == "resource" and "storage" in b.type]
    if not req.farming:
        add(soft, "R8.3-e", "Storage placement (farming)", [], nc="Not a farming layout")
    elif not storages or th is None or not defs:
        add(soft, "R8.3-e", "Storage placement (farming)", [], nc="Needs storages, a Town Hall and defenses")
    else:
        core = _center(th)
        sd = sum(math.dist(_center(b), core) for b in storages) / len(storages)
        dd = sum(math.dist(_center(b), core) for b in defs) / len(defs)
        storage_msg = f"storages average {sd:.1f} tiles from the core vs defenses {dd:.1f}"
        add(soft, "R8.3-e", "Storage placement (farming)", [storage_msg] if sd > dd else [],
            ok="storages sit closer to the core than defenses")
    traps = [b for b in bs if b.category == "trap"]
    if not traps or th is None:
        add(soft, "R8.3-f", "Trap paths", [], nc="No traps (or no Town Hall) in the layout")
    else:
        core = _center(th)
        edges = [(n / 2, 0), (n, n / 2), (n / 2, n), (0, n / 2)]
        ground = [t for t in traps if t.type in ("giant_bomb", "spring_trap")]
        air = [t for t in traps if "air_mine" in t.type]
        errs = []
        for e in edges:
            if not any(_seg_dist(_center(t), e, core) <= 3 for t in ground):
                errs.append(f"no Giant Bomb / Spring Trap near the ground path from edge {e} to the core")
        for ad in [d for d in defs if d.type == "air_defense"]:
            if not any(math.dist(_center(t), _center(ad)) <= 5 for t in air):
                errs.append(f"no Air Mine on the air path to {ad.id}")
        add(soft, "R8.3-f", "Trap paths", errs, ok="ground and air paths have traps")
    add(soft, "R8.3-g", "Compartments", [], nc="Needs wall tiles" if not walls else "Compartment analysis not implemented; review manually")
    cc = next((b for b in bs if b.category == "clan_castle"), None)
    if cc is None:
        add(soft, "R8.3-h", "CC position (lure-able)", [], nc="No Clan Castle in the layout")
    else:
        r = float((profiles.get("clan_castle") or {}).get("range_max", 12))
        ed = _edge_dist(cc, n)
        cc_msg = f"CC trigger radius {r:.0f} reaches the edge (CC {ed:.0f} tiles from it)"
        add(soft, "R8.3-h", "CC position (lure-able)", [cc_msg] if ed < r else [],
            ok=f"CC is {ed:.0f} tiles from the edge (radius {r:.0f})")
    return LayoutCheckResponse(slot=req.slot, editable_now=editable, applies=applies, hard=hard, soft=soft,
                               passed_hard=not any(c.status == "fail" for c in hard))


def from_base(base: BaseMap, town_hall: Optional[int], slot: LayoutSlot, war_state: WarState,
              farming: bool) -> LayoutCheckRequest:
    if base.grid is None:
        raise ValueError("The base has no grid calibration; calibrate the 4 corners first")
    g = Grid(base.grid)
    bs = []
    for f in footprints(base, g):
        bs.append(LayoutBuilding(id=f.id, type=f.type, category=CATEGORY_FOR.get(f.type, "defense"),
                                 x=max(0, min(g.n - f.w, f.x)), y=max(0, min(g.n - f.h, f.y)), w=f.w, h=f.h))
    return LayoutCheckRequest(town_hall=town_hall, slot=slot, war_state=war_state, farming=farming, buildings=bs)
