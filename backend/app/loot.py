"""Battle-mode loot estimate (WARROOM_RULES 6). All percentages and caps come from config;
the estimator refuses to run while the table for the defender's Town Hall is empty."""
from __future__ import annotations

from . import gameconfig
from .schemas import LootRequest, LootResponse


def estimate(req: LootRequest) -> LootResponse:
    loot = gameconfig.get("loot", default={}) or {}
    th = str(req.defender_th)
    pct, cap = loot.get("storage_pct", {}).get(th), loot.get("storage_cap", {}).get(th)
    dpct, dcap = loot.get("dark_storage_pct", {}).get(th), loot.get("dark_storage_cap", {}).get(th)
    if pct is None or cap is None:
        return LootResponse(available=False, notes=[
            f"No loot table for defender Town Hall {th} in config/game_constants.json; fill storage_pct/storage_cap "
            "from an official source first. WARROOM does not guess loot values."])
    mult = float((loot.get("attacking_down_multiplier", {}) or {}).get(str(req.attacker_th - req.defender_th), 1.0)) \
        if req.attacker_th > req.defender_th else 1.0
    col = float(loot.get("collector_pct", 50)) / 100
    out, notes = {}, []
    for res, amount in req.storages.items():
        dark = res == "dark_elixir"
        p, c = (dpct, dcap) if dark else (pct, cap)
        if p is None or c is None:
            notes.append(f"No {res} table for TH{th}; skipped")
            continue
        out[res] = int(min(amount * float(p) / 100, float(c)) * mult)
    for res, amount in req.collectors.items():
        out[res] = out.get(res, 0) + int(amount * col * mult)
    for res, amount in req.th_loot.items():
        out[res] = out.get(res, 0) + int(amount * mult)
        notes.append(f"Town Hall {res} is only looted when the Town Hall is fully destroyed")
    if mult != 1.0:
        notes.append(f"Attacking down: loot multiplied by {mult}")
    notes.append("Estimate from config values; loot is gained progressively as buildings take damage")
    return LootResponse(available=True, estimate=out, notes=notes)
