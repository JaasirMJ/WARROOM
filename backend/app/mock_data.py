"""Deterministic mock LLM outputs (spec 8.4). Everything here is labeled simulated."""
from __future__ import annotations

from typing import Any, Optional

from .constants import THREAT_TYPES


def _scout() -> dict:
    dets = [
        ("town_hall_1", "town_hall", 0.50, 0.45, 0.90, "estimated"),
        ("clan_castle_1", "clan_castle", 0.46, 0.38, 0.40, "unknown"),
        ("inferno_tower_1", "inferno_tower", 0.40, 0.50, 0.80, "estimated"),
        ("inferno_tower_2", "inferno_tower", 0.60, 0.50, 0.78, "estimated"),
        ("scattershot_1", "scattershot", 0.55, 0.30, 0.70, "estimated"),
        ("air_defense_1", "air_defense", 0.35, 0.35, 0.75, "estimated"),
        ("eagle_artillery_1", "eagle_artillery", 0.50, 0.60, 0.72, "estimated"),
    ]
    return {
        "image_ok": True,
        "detections": [
            {"id": i, "type": t, "x": x, "y": y, "level": None, "confidence": c, "status": s}
            for i, t, x, y, c, s in dets
        ],
        "missing_info": [],
        "assumptions": ["Simulated scout output (mock provider); not read from the image"],
        "grid": {"top": {"x": 0.5, "y": 0.04}, "right": {"x": 0.96, "y": 0.5},
                 "bottom": {"x": 0.5, "y": 0.96}, "left": {"x": 0.04, "y": 0.5}},
    }


def _dump(obj: Any) -> Any:
    return obj.model_dump() if hasattr(obj, "model_dump") else obj


def _tactician(ctx: dict) -> dict:
    """Simulated plan in the WARROOM_RULES 10 format. First attempt deliberately leaves the last
    known threat without a response so the Critic forces exactly one visible revision."""
    from .grid import Grid
    from .schemas import BaseMap
    base_obj = ctx.get("base")
    base = _dump(base_obj) or {}
    army = _dump(ctx.get("army")) or {}
    feedback = ctx.get("feedback")
    objections = ctx.get("objections") or []
    mode = ctx.get("mode") or "war"
    dets = base.get("detections", [])
    threats = [d for d in dets if d["type"] in THREAT_TYPES and d.get("status") != "unknown"]
    cc = next((d for d in dets if d["type"] == "clan_castle"), None)
    th = next((d for d in dets if d["type"] == "town_hall"), None)
    grid = None
    try:
        bm = base_obj if isinstance(base_obj, BaseMap) else BaseMap.model_validate(base)
        grid = Grid(bm.grid) if bm.grid else None
    except Exception:
        grid = None

    def border(i: int) -> dict:          # outer border strip on the south-east edge (always valid, RULES 3.1)
        if grid is None:
            return {"x": 0.5, "y": 0.95}
        p = grid.to_image(grid.n - 0.5, grid.n - 6 - 2 * i)
        return {"x": round(p.x, 4), "y": round(p.y, 4)}

    deployment, responses = [], []
    for i, d in enumerate(threats, start=1):
        deployment.append({"order": i, "action": f"Send attackers at {d['id']} (simulated)",
                           "x": min(1.0, max(0.0, d["x"] + 0.03)), "y": min(1.0, max(0.0, d["y"] + 0.05)),
                           "target_id": d["id"]})
        responses.append({"detection_id": d["id"],
                          "response": f"Commit a dedicated group to take out {d['type'].replace('_', ' ')} early",
                          "deployment_orders": [i], "explanation": "Simulated response"})
    if cc:
        deployment.append({"order": len(deployment) + 1, "action": f"Lure the Clan Castle troops from {cc['id']} (simulated)",
                           "x": cc["x"], "y": min(1.0, cc["y"] + 0.08), "target_id": cc["id"]})
    if not feedback and responses:
        responses = responses[:-1]
    if not deployment:
        deployment = [{"order": 1, "action": "Deploy main army from the entry (simulated)", "x": 0.5, "y": 0.9, "target_id": None}]

    troops = dict(army.get("troops", {}))
    spells = dict(army.get("spells", {}))
    heroes = list(dict.fromkeys(army.get("heroes_available", [])))
    funnel_drops, main_drops = [], []
    for j, (unit, n) in enumerate(troops.items()):
        first = n // 3
        if first:
            funnel_drops.append({"unit": unit, "kind": "troop", "count": first, "action": "drag", "at": border(j), "to": border(j + 1)})
        if n - first:
            main_drops.append({"unit": unit, "kind": "troop", "count": n - first, "action": "tap", "at": border(j + 2)})
    hero_drops = [{"unit": h, "kind": "hero", "count": 1, "action": "hero_icon", "at": border(4 + k)} for k, h in enumerate(heroes)]
    cc_drops = [{"unit": u, "kind": "cc", "count": n, "action": "cc_icon", "at": border(6)}
                for u, n in army.get("cc_troops", {}).items() if n > 0]
    siege = (army.get("siege") or {}).get("type")
    if siege:
        cc_drops.append({"unit": siege, "kind": "siege", "count": 1, "action": "siege_icon", "at": border(7)})
    spell_casts = []
    targets = threats or dets
    for k, (sp, n) in enumerate(spells.items()):
        for m in range(n):
            t = targets[(k + m) % len(targets)] if targets else {"x": 0.5, "y": 0.5, "id": "core"}
            spell_casts.append({"spell": sp, "at": {"x": t["x"], "y": t["y"]}, "trigger": f"when the main group reaches {t['id']}"})
    def stamp(items: list[dict], start: int, end: int) -> list[dict]:
        """Exact elapsed times, evenly spaced inside the phase window (simulated timing for the voice coach)."""
        step = (end - start) / max(1, len(items))
        return [{**it, "at_time": f"{int(start + k * step) // 60}:{int(start + k * step) % 60:02d}"}
                for k, it in enumerate(items)]

    funnel_drops = stamp(funnel_drops, 0, 15)
    main_push = stamp(main_drops + cc_drops, 20, 50)
    spell_casts = stamp(spell_casts, 40, 85)
    hero_drops = stamp(hero_drops, 60, 75)
    abilities = stamp([{"hero": h, "trigger": "hero HP below 50%"} for h in heroes], 90, 110)
    phases = [
        {"name": "funnel", "start": "0:00", "end": "0:20", "drops": funnel_drops, "spells": [], "abilities": []},
        {"name": "main_push", "start": "0:20", "end": "1:30", "drops": main_push, "spells": spell_casts, "abilities": []},
        {"name": "hero_dive", "start": "1:00", "end": "2:00", "drops": hero_drops, "spells": [], "abilities": abilities},
        {"name": "cleanup", "start": "2:00", "end": "3:00", "drops": [], "spells": [], "abilities": []},
    ]
    live_calls = [{"at": "1:30", "metric": "destruction", "op": "lt", "value": 50,
                   "then": "Drop remaining troops toward the Town Hall side"}]
    if th:
        live_calls.append({"at": "2:15", "metric": "th_alive", "op": "is", "value": True,
                           "then": "Send the Clan Castle and remaining spells at the Town Hall"})
    entry = border(3)
    return {
        "summary": ("Revised simulated plan: " if feedback else "Simulated plan: ")
        + "enter from the south-east edge and clear threats in order.",
        "entry": {"point": entry, "label": "South-east edge (simulated)"},
        "funnel": "Funnel toward the core from the south-east (simulated)",
        "funnel_points": [border(1), border(5)],
        "priority_targets": [d["id"] for d in threats],
        "threat_responses": responses,
        "deployment": deployment,
        "spell_timings": ["Use spells when the main group reaches the core (simulated)"] if spells else [],
        "possible_trap_zones": [{"polygon": [{"x": 0.45, "y": 0.7}, {"x": 0.55, "y": 0.7}, {"x": 0.5, "y": 0.78}],
                                 "label": "possible trap zone (uncertain)", "uncertain": True}],
        "troops_used": troops, "spells_used": spells,
        "cc_troops_used": dict(army.get("cc_troops", {})), "cc_spells_used": dict(army.get("cc_spells", {})),
        "heroes_used": heroes, "siege_used": siege,
        "risks": ["Simulated plan: not based on real analysis"],
        "assumptions": ["Troop and spell levels not given; assumed adequate (simulated)",
                        "Inferno Towers assumed in single-target mode (simulated)"],
        "missing_info": [],
        "mode": mode, "star_goal": 3, "attack_style": "hybrid",
        "star_reasoning": "Simulated: Town Hall near the centre; single-target Infernos assumed",
        "phases": phases, "live_calls": live_calls,
        "objection_responses": [
            {"objection_id": o.id, "action": "justified", "note": "Simulated justification: same entry kept on purpose; army differs"}
            if o.rule_id == "R12.3" else
            {"objection_id": o.id, "action": "fixed", "note": "Addressed in this revision (simulated)"}
            for o in objections],
    }


def _advisor(ctx: dict) -> dict:
    """Deterministic simulated advice built only from the army and the game-data table passed in."""
    base = _dump(ctx.get("base")) or {}
    army = _dump(ctx.get("army")) or {}
    available = ctx.get("available_troops") or {}        # name -> {"space": n}
    threats = [d["id"] for d in base.get("detections", [])
               if d["type"] in THREAT_TYPES and d.get("status") != "unknown"]
    troops = dict(army.get("troops", {}))
    half = {k: v // 2 for k, v in troops.items() if v // 2 > 0}
    strategies = [
        {"name": "Full commit, single entry (simulated)", "summary": "Deploy everything from one side behind the funnel.",
         "entry_label": "South edge", "troops_used": troops, "spells_used": dict(army.get("spells", {})),
         "heroes_used": list(dict.fromkeys(army.get("heroes_available", []))), "counters": threats,
         "risks": ["Simulated suggestion"]},
        {"name": "Split: funnel group then main push (simulated)", "summary": "Send half first to clear the edge, then the rest.",
         "entry_label": "West edge", "troops_used": half, "spells_used": {}, "heroes_used": [],
         "counters": threats[: max(1, len(threats) // 2)], "risks": ["Simulated suggestion", "Half the army may be idle early"]},
    ]
    cap = int(army.get("army_capacity", 0))
    ranked = sorted(available.items(), key=lambda kv: (-int(kv[1].get("space", 1)), kv[0]))
    alts = []
    if ranked and cap > 0:
        name, info = ranked[0]
        sp = max(1, int(info.get("space", 1)))
        if cap // sp > 0:
            alts.append({"name": f"Mass {name} (simulated)", "troops": {name: cap // sp}, "spells": {},
                         "rationale": f"Fill all {cap} housing space with {name}.", "counters": threats,
                         "tradeoffs": ["Simulated suggestion", "One troop type: weak to a single hard counter"]})
        if len(ranked) > 1:
            n2, i2 = ranked[-1]
            sp2 = max(1, int(i2.get("space", 1)))
            first = (cap // 2) // sp
            rest = cap - first * sp
            if first > 0 and rest // sp2 > 0:
                alts.append({"name": f"{name} + {n2} mix (simulated)", "troops": {name: first, n2: rest // sp2},
                             "spells": {}, "rationale": "Heavy core with cheap support to fill the gaps.",
                             "counters": threats[:1], "tradeoffs": ["Simulated suggestion"]})
    return {"strategies": strategies, "alternative_armies": alts,
            "assumptions": ["Simulated advice (mock provider); not an analysis of this base"]}


def get(kind: str, ctx: Optional[dict] = None) -> dict:
    ctx = ctx or {}
    if kind == "scout":
        return _scout()
    if kind == "tactician":
        return _tactician(ctx)
    if kind == "critic":
        return {"approved": True, "unaddressed_threats": [], "issues": [], "required_changes": []}
    if kind == "advisor":
        return _advisor(ctx)
    if kind == "explain":
        return {"text": ctx.get("template", "Simulated explanation (mock provider).")}
    raise ValueError(f"unknown mock kind {kind!r}")
