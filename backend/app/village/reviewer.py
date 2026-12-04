"""Independent village reviewer (spec 8.13). Recomputes every check from the input; never trusts planner state."""
from __future__ import annotations

from collections import Counter, defaultdict

from ..schemas import VillageInput, VillagePlan, VillageReview
from .. import gameconfig
from .planner import cwl_windows, hero_of, is_hero_upgrade, norm, uses_of, war_windows


def _overlap(a0: int, a1: int, b0: int, b1: int) -> bool:
    return a0 < b1 and b0 < a1


def check_plan(v: VillageInput, plan: VillagePlan) -> list[str]:
    problems: list[str] = []
    cands = {c.id: c for c in v.candidates}
    builders = {b.name: b for b in v.builders}
    heroes = {h.name: h for h in v.heroes}
    wars, cwls = war_windows(v), cwl_windows(v)
    books = gameconfig.get("magic_items", default={}) or {}
    used_items: Counter = Counter()

    ids = [s.candidate_id for s in plan.schedule] + [s.candidate_id for s in plan.skipped]
    for cid, n in Counter(ids).items():
        if n > 1:
            problems.append(f"Candidate '{cid}' appears {n} times")
    for cid in ids:
        if cid not in cands:
            problems.append(f"Unknown candidate id '{cid}'")

    by_slot: dict[str, list] = defaultdict(list)
    by_hero: dict[str, list] = defaultdict(list)
    spend: Counter = Counter()
    for it in plan.schedule:
        c = cands.get(it.candidate_id)
        if c is None:
            continue
        uses = uses_of(c)
        if it.slot.startswith("builder:"):
            name = it.slot.split(":", 1)[1]
            b = builders.get(name)
            if uses != "builder":
                problems.append(f"{c.id}: builder slot used for a {uses} task")
            if b is None:
                problems.append(f"{c.id}: unknown builder '{name}'")
            elif b.locked:
                problems.append(f"{c.id}: uses locked builder '{name}'")
            elif it.start_minute < (b.minutes_remaining or 0):
                problems.append(f"{c.id}: starts at {it.start_minute} before builder '{name}' is free ({b.minutes_remaining})")
        elif it.slot in ("lab", "pet_house", "blacksmith"):
            station = {"lab": v.lab, "pet_house": v.pet_house, "blacksmith": v.blacksmith}[it.slot]
            if uses != it.slot:
                problems.append(f"{c.id}: {it.slot} slot used for a {uses} task")
            elif station is None:
                problems.append(f"{c.id}: uses a {it.slot} the village does not have")
            elif it.start_minute < (station.minutes_remaining or 0):
                problems.append(f"{c.id}: starts at {it.start_minute} before the {it.slot} is free ({station.minutes_remaining})")
        elif it.slot == "none":
            if uses != "none":
                problems.append(f"{c.id}: 'none' slot used for a {uses} task")
        else:
            problems.append(f"{c.id}: invalid slot '{it.slot}'")
        if it.slot != "none":
            by_slot[it.slot].append(it)
        if it.start_minute < 0:
            problems.append(f"{c.id}: negative start")
        expected = 0 if it.used_item else c.duration_minutes
        if it.used_item:
            used_items[it.used_item] += 1
            if c.category not in books.get(it.used_item, []):
                problems.append(f"{c.id}: {it.used_item} cannot finish a {c.category} upgrade")
        if it.finish_minute - it.start_minute != expected:
            problems.append(f"{c.id}: duration {it.finish_minute - it.start_minute} != {expected}")
        cap = v.storage_caps.get(c.resource)
        if cap is not None and c.cost > cap:
            problems.append(f"{c.id}: cost {c.cost} exceeds the {c.resource} storage cap {cap} (R9.4-a)")
        if it.finish_minute > v.horizon_minutes:
            problems.append(f"{c.id}: finishes at {it.finish_minute}, past the horizon {v.horizon_minutes}")
        spend[c.resource] += c.cost
        if is_hero_upgrade(c):
            hero = hero_of(c)
            if hero not in heroes:
                problems.append(f"{c.id}: hero '{hero}' does not exist")
                continue
            h = heroes[hero]
            if h.upgrading_minutes_remaining is not None and it.start_minute < h.upgrading_minutes_remaining:
                problems.append(f"{c.id}: overlaps {hero}'s in-progress upgrade (busy until {h.upgrading_minutes_remaining})")
            if not h.available and h.upgrading_minutes_remaining is None:
                problems.append(f"{c.id}: {hero} has unknown availability")
            if not v.allow_hero_upgrade_during_war and it.finish_minute > it.start_minute:
                for (ws, we, label) in wars + cwls:
                    if _overlap(it.start_minute, it.finish_minute, ws, we):
                        problems.append(f"{c.id}: {hero} upgrade overlaps {label} (R9.5)")
                for r in v.rules:
                    if not r.enabled or (r.hero and r.hero != hero):
                        continue
                    held = any(it.finish_minute > ws - (r.value or 0) and it.start_minute < we for ws, we, _ in wars)
                    if r.kind == "hold_hero_for_war" and held:
                        problems.append(f"{c.id}: violates rule '{r.id}'")
                    in_cwl = any(_overlap(it.start_minute, it.finish_minute, ws, we) for ws, we, _ in cwls)
                    if r.kind == "no_hero_upgrade_during_cwl" and in_cwl:
                        problems.append(f"{c.id}: violates rule '{r.id}'")
            if it.finish_minute > it.start_minute:
                by_hero[hero].append(it)

    for slot, items in by_slot.items():
        items = sorted(items, key=lambda i: i.start_minute)
        for a, b in zip(items, items[1:]):
            if _overlap(a.start_minute, a.finish_minute, b.start_minute, b.finish_minute):
                problems.append(f"Overlap on {slot}: {a.candidate_id} and {b.candidate_id}")
    for hero, items in by_hero.items():
        items = sorted(items, key=lambda i: i.start_minute)
        for a, b in zip(items, items[1:]):
            if _overlap(a.start_minute, a.finish_minute, b.start_minute, b.finish_minute):
                problems.append(f"Overlapping upgrades of {hero}: {a.candidate_id} and {b.candidate_id}")
    # R9.4-b ledger: stock + income up to each start must cover everything committed by then
    sched = [(it, cands[it.candidate_id]) for it in plan.schedule if it.candidate_id in cands]
    for res in set(c.resource for _, c in sched):
        rate = v.income_per_hour.get(res, 0)
        times = sorted({it.start_minute for it, c in sched if c.resource == res})
        for t in times:
            committed = sum(c.cost for it, c in sched if c.resource == res and it.start_minute <= t)
            avail = v.resources.get(res, 0) + rate * t / 60
            if committed > avail + 1e-6:
                problems.append(f"Overspend on {res} by minute {t}: {committed} > {avail:.0f} available")
                break
    for item, n in used_items.items():
        if n > v.magic_items.get(item, 0):
            problems.append(f"{item} used {n} times but only {v.magic_items.get(item, 0)} in stock")
    # R12.4 max builders on a category at once
    for r in v.rules:
        if r.enabled and r.kind == "max_builders_on_category" and r.category:
            jobs = [it for it, c in sched if c.category == r.category and it.slot.startswith("builder:")]
            for it in jobs:
                concurrent = sum(1 for o in jobs if o.start_minute <= it.start_minute < o.finish_minute)
                if concurrent > int(r.value or 0):
                    problems.append(f"Rule '{r.id}': {concurrent} builders on {r.category} at minute "
                                    f"{it.start_minute} (max {int(r.value or 0)})")
                    break
    # R9.3 Town Hall caps
    caps = (gameconfig.get("max_levels_by_th", default={}) or {}).get(str(v.town_hall or ""), {})
    for it, c in sched:
        k = norm(c.hero or c.name)
        if c.target_level and k in caps and c.target_level > int(caps[k]):
            problems.append(f"{c.id}: level {c.target_level} exceeds the Town Hall max {caps[k]} (R9.3)")
    return problems


def template_explanation(plan: VillagePlan, approved: bool) -> str:
    n, k = len(plan.schedule), len(plan.skipped)
    head = "Recommended schedule" if approved else "Schedule has problems"
    parts = [f"{head}: {n} upgrade(s) scheduled, {k} skipped."]
    for s in plan.skipped[:5]:
        parts.append(f"{s.name}: {s.reason}.")
    return " ".join(parts)


def review_village(v: VillageInput, plan: VillagePlan) -> VillageReview:
    problems = check_plan(v, plan)
    missing: list[str] = []
    if not war_windows(v) and not cwl_windows(v):
        missing.append("No war or CWL window entered; hero war rules were not applied")
    if not v.candidates:
        missing.append("No upgrade candidates entered")
    if not v.builders:
        missing.append("No builders entered")
    approved = not problems
    return VillageReview(approved=approved, problems=problems, risks=list(plan.warnings), missing_info=missing,
                         explanation=template_explanation(plan, approved))
