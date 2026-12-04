"""Deterministic village planner (spec 8.13 + WARROOM_RULES 9). All times are minutes from now.

Slots: unlocked builders, the Lab, the Pet House, the Blacksmith (one task each at a time) and
`none` (no shared slot). Hero upgrades never overlap a war Battle Day or CWL window unless the
user overrides (R9.5-a/b). Costs must fit the storage cap (R9.4-a) and the resource ledger
(stock + projected income - committed spending) at every later point (R9.4-b); starts wait for
income in 15-minute steps. Simplifications (DECISIONS): earliest-free slot only; income above a
storage cap is not clipped (a warning is raised instead).
"""
from __future__ import annotations

import math
from typing import Optional

from .. import gameconfig
from ..schemas import (Candidate, HeroDowntime, LedgerRow, ScheduleItem, SkipCode, SkippedItem, VillageInput, VillagePlan)

DEFAULT_PRIORITY = {"lab": 0, "hero": 1, "pet": 1, "equipment": 2, "defense": 2, "economy": 3, "wall": 4, "other": 4}
OFFENSE = {"lab", "hero", "pet", "equipment"}
STEP = 15


def uses_of(c: Candidate) -> str:
    if c.uses:
        return c.uses
    return {"lab": "lab", "pet": "pet_house", "equipment": "blacksmith"}.get(c.category, "builder")


def priority_of(c: Candidate) -> int:
    return c.priority if c.priority is not None else DEFAULT_PRIORITY[c.category]


def hero_of(c: Candidate):
    if c.category == "hero" or c.hero:
        return c.hero
    return None


def is_hero_upgrade(c: Candidate) -> bool:
    return c.category == "hero" or bool(c.hero)


def war_windows(v: VillageInput) -> list[tuple[int, int, str]]:
    w = [(x.start, x.end, x.label or "war") for x in v.war_windows]
    if v.war_start_in_minutes is not None and v.war_end_in_minutes is not None:
        w.insert(0, (v.war_start_in_minutes, v.war_end_in_minutes, "war"))
    return w


def cwl_windows(v: VillageInput) -> list[tuple[int, int, str]]:
    return [(x.start, x.end, x.label or "CWL") for x in v.cwl_windows]


def norm(name: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in name.lower()).strip("_")


class Ledger:
    def __init__(self, v: VillageInput):
        self.stock = dict(v.resources)
        self.rate = dict(v.income_per_hour)
        self.events: list[tuple[int, str, int]] = []

    def balance(self, res: str, t: int) -> float:
        return (self.stock.get(res, 0) + self.rate.get(res, 0) * t / 60
                - sum(c for (et, r, c) in self.events if r == res and et <= t))

    def deficit(self, res: str, cost: int, s: int) -> float:
        points = [s] + [et for (et, r, _) in self.events if r == res and et >= s]
        return max(cost - self.balance(res, t) for t in points)

    def earliest(self, res: str, cost: int, s0: int, limit: int) -> Optional[int]:
        if cost == 0 or self.deficit(res, cost, s0) <= 0:
            return s0
        if self.rate.get(res, 0) <= 0:
            return None
        s = int(math.ceil(s0 / STEP) * STEP)
        while s <= limit:
            if self.deficit(res, cost, s) <= 0:
                return s
            s += STEP
        return None

    def add(self, res: str, cost: int, t: int) -> None:
        self.events.append((t, res, cost))


def plan_village(v: VillageInput) -> VillagePlan:
    plan = VillagePlan()
    wars, cwls = war_windows(v), cwl_windows(v)
    free = {f"builder:{b.name}": (b.minutes_remaining or 0) for b in v.builders if not b.locked}
    free["lab"] = v.lab.minutes_remaining or 0
    if v.pet_house is not None:
        free["pet_house"] = v.pet_house.minutes_remaining or 0
    if v.blacksmith is not None:
        free["blacksmith"] = v.blacksmith.minutes_remaining or 0
    heroes = {h.name: h for h in v.heroes}
    hero_busy: dict[str, int] = {}
    hero_unknown: set[str] = set()
    for h in v.heroes:
        hero_busy[h.name] = h.upgrading_minutes_remaining or 0
        if h.upgrading_minutes_remaining is not None:
            rem = h.upgrading_minutes_remaining
            plan.hero_downtime.append(HeroDowntime(hero=h.name, start_minute=0, finish_minute=rem, source="in_progress"))
            for (ws, we, label) in wars + cwls:
                if rem > ws:
                    plan.warnings.append(f"{h.name} is already upgrading and will still be busy at the start of {label} "
                                         f"(free at minute {rem}, {label} starts at {ws})")
                    plan.conflicts.append(f"{h.name} in-progress upgrade overlaps {label}")
        elif not h.available:
            hero_unknown.add(h.name)
    ledger = Ledger(v)
    items = dict(v.magic_items)
    books = gameconfig.get("magic_items", default={}) or {}
    th_caps = (gameconfig.get("max_levels_by_th", default={}) or {}).get(str(v.town_hall or ""), {})
    cat_limits = {r.category: int(r.value or 0) for r in v.rules if r.enabled and r.kind == "max_builders_on_category" and r.category}
    if any(c.target_level for c in v.candidates) and not th_caps:
        plan.warnings.append("Town Hall max levels are not configured; target levels were not checked (R9.3)")

    def skip(c: Candidate, code: SkipCode, reason: str) -> None:
        plan.skipped.append(SkippedItem(candidate_id=c.id, name=c.name, reason_code=code, reason=reason))
        if code in ("war_conflict", "cwl_conflict", "exceeds_storage_cap", "user_rule"):
            plan.conflicts.append(f"{c.name}: {reason}")

    for c in sorted(v.candidates, key=lambda c: (priority_of(c), c.duration_minutes, c.id)):
        hero = hero_of(c)
        hero_up = is_hero_upgrade(c)
        if hero_up and hero not in heroes:
            skip(c, "unknown_hero", f"Hero '{hero}' is not in your hero list"); continue
        if hero_up and hero in hero_unknown:
            skip(c, "hero_unavailable", f"{hero} is unavailable; enter the remaining upgrade time"); continue
        key = norm(c.hero or c.name)
        if c.target_level and key in th_caps and c.target_level > int(th_caps[key]):
            skip(c, "exceeds_th_max", f"Level {c.target_level} exceeds the Town Hall {v.town_hall} max {th_caps[key]} (R9.3)"); continue
        cap = v.storage_caps.get(c.resource)
        if cap is not None and c.cost > cap:
            skip(c, "exceeds_storage_cap", f"Costs {c.cost} {c.resource} but storage holds {cap}; upgrade storage first (R9.4-a)"); continue
        uses = uses_of(c)
        if uses == "builder":
            if not any(k.startswith("builder:") for k in free):
                skip(c, "no_slot", "No unlocked builder is available"); continue
            slot = min((k for k in free if k.startswith("builder:")), key=lambda k: (free[k], k))
        elif uses in ("lab", "pet_house", "blacksmith"):
            if uses not in free:
                skip(c, "no_slot", f"No {uses.replace('_', ' ')} in this village"); continue
            slot = uses
        else:
            slot = "none"
        start = free.get(slot, 0)
        if hero_up:
            start = max(start, hero_busy.get(hero, 0))
        if uses == "builder" and c.category in cat_limits:     # R12.4 "max N builders on <category>"
            limit = cat_limits[c.category]
            while True:
                busy = [s for s in plan.schedule if s.category == c.category and s.slot.startswith("builder:")
                        and s.start_minute <= start < s.finish_minute]
                if len(busy) < limit:
                    break
                start = min(s.finish_minute for s in busy)
        book = None
        if c.use_book:
            book = next((b for b, cats in books.items() if c.category in cats and items.get(b, 0) > 0), None)
            if book is None:
                plan.warnings.append(f"{c.name}: no matching magic item in stock; scheduled normally")
        duration = 0 if book else c.duration_minutes
        afford = ledger.earliest(c.resource, c.cost, start, v.horizon_minutes)
        if afford is None:
            have = ledger.balance(c.resource, start)
            rate = v.income_per_hour.get(c.resource, 0)
            skip(c, "insufficient_resources",
                 f"Needs {c.cost} {c.resource}, have {int(have)} (short by {int(c.cost - have)})"
                 + (f"; income {rate}/h is not enough within the horizon" if rate else "")); continue
        waited = afford - start
        start = afford
        finish = start + duration
        if finish > v.horizon_minutes:
            skip(c, "beyond_horizon", f"Would finish at minute {finish}, after the {v.horizon_minutes}-minute horizon"); continue
        if hero_up and not v.allow_hero_upgrade_during_war and duration > 0:
            blocked: Optional[tuple[SkipCode, str]] = None
            for r in v.rules:
                if not r.enabled or (r.hero and r.hero != hero):
                    continue
                if r.kind == "hold_hero_for_war":
                    for (ws, we, label) in wars:
                        if finish > ws - (r.value or 0) and start < we:
                            blocked = ("user_rule", f"Rule '{r.id}' holds {hero} for war: upgrade would run {start}-{finish}, "
                                                    f"{label} {ws}-{we} (buffer {r.value or 0:g} min)")
                if r.kind == "no_hero_upgrade_during_cwl" and blocked is None:
                    for (ws, we, label) in cwls:
                        if finish > ws and start < we:
                            blocked = ("user_rule", f"Rule '{r.id}': no hero upgrades during CWL "
                                                    f"({start}-{finish} overlaps {label} {ws}-{we})")
                if blocked:
                    break
            if blocked is None:
                for (ws, we, label) in wars:
                    if start < we and finish > ws:
                        blocked = ("war_conflict", f"{hero} would be upgrading {start}-{finish}, overlapping {label} {ws}-{we} (R9.5-a)")
                        break
            if blocked is None:
                for (ws, we, label) in cwls:
                    if start < we and finish > ws:
                        blocked = ("cwl_conflict", f"{hero} would be upgrading {start}-{finish}, overlapping {label} {ws}-{we} (R9.5-b)")
                        break
            if blocked:
                skip(c, *blocked); continue
        ledger.add(c.resource, c.cost, start)
        if book:
            items[book] -= 1
            plan.items_spent[book] = plan.items_spent.get(book, 0) + 1
        reason = f"{c.category} upgrade on {slot}" + (" (earliest free slot)" if uses == "builder" else "")
        if waited > 0:
            reason += f"; waits {waited} min for {c.resource} income"
        if book:
            reason += f"; finished instantly with {book}"
        plan.schedule.append(ScheduleItem(candidate_id=c.id, name=c.name, category=c.category, slot=slot,
                                          start_minute=start, finish_minute=finish, reason=reason, used_item=book))
        if slot != "none":
            free[slot] = finish
        if hero_up and duration > 0:
            hero_busy[hero] = finish
            plan.hero_downtime.append(HeroDowntime(hero=hero, start_minute=start, finish_minute=finish, source="scheduled"))

    # ---- soft checks (R9.5-c..f) and ledger (R9.6)
    for k, t in free.items():
        if k.startswith("builder:") and v.horizon_minutes - t > 360:
            plan.warnings.append(f"{k.split(':', 1)[1]} is idle from minute {t} (R9.5-e: avoid idle builders)")
    if v.raid_windows and any(c.resource == "capital_gold" for c in v.candidates):
        plan.warnings.append("Capital Gold upgrades: plan spending around Raid Weekend (R9.5-d)")
    first_war = min((w[0] for w in wars + cwls), default=None)
    if first_war is not None:
        late_off = [s for s in plan.schedule if s.category in OFFENSE and s.start_minute >= first_war]
        early_def = [s for s in plan.schedule if s.category not in OFFENSE and s.start_minute < first_war]
        if late_off and early_def:
            plan.warnings.append("Offense upgrades start after the war window while defenses start before it (R9.5-f: prioritise offense)")
    for res in sorted(set(v.resources) | {c.resource for c in v.candidates}):
        spent = sum(c for (_, r, c) in ledger.events if r == res)
        rate = v.income_per_hour.get(res, 0)
        end = int(ledger.balance(res, v.horizon_minutes))
        pts = [0] + [t for (t, r, _) in ledger.events if r == res]
        mn = int(min(ledger.balance(res, t) for t in pts))
        cap = v.storage_caps.get(res)
        notes = []
        if cap is not None and v.resources.get(res, 0) + rate * v.horizon_minutes / 60 - spent > cap:
            notes.append("projected stock exceeds the storage cap; extra income would be lost")
            plan.conflicts.append(f"{res}: projected stock exceeds the storage cap")
        plan.ledger.append(LedgerRow(resource=res, stock=v.resources.get(res, 0), income_per_hour=rate, storage_cap=cap,
                                     total_cost=spent, projected_end_balance=end, min_balance=mn, notes=notes))
    plan.conflicts = list(dict.fromkeys(plan.conflicts))
    return plan
