"""Pure-code army and plan validation (spec 8.8). Levels are out of scope."""
from __future__ import annotations

from collections import Counter
from typing import Optional

from .. import gamedata, gameconfig
from ..schemas import ArmyInput, AttackPlan, ValidatorResult


def _negatives(label: str, counts: dict) -> list[str]:
    return [f"{label} '{k}' has a negative count ({v})" for k, v in (counts or {}).items()
            if isinstance(v, (int, float)) and v < 0]


def _space(label: str, counts: dict, data: dict, errors: list[str]) -> int:
    total = 0
    for name, n in (counts or {}).items():
        if name not in data:
            errors.append(f"{label} '{name}' is not in game data")
            continue
        total += int(data[name].get("space", 0)) * max(0, int(n))
    return total


def validate_army(army: ArmyInput, troops_data: Optional[dict] = None, spells_data: Optional[dict] = None,
                  heroes_data: Optional[dict] = None) -> ValidatorResult:
    troops_data = gamedata.troops() if troops_data is None else troops_data
    spells_data = gamedata.spells() if spells_data is None else spells_data
    heroes_data = gamedata.heroes() if heroes_data is None else heroes_data
    errors: list[str] = []
    for label, counts in (("Troop", army.troops), ("Spell", army.spells),
                          ("Clan Castle troop", army.cc_troops), ("Clan Castle spell", army.cc_spells)):
        errors += _negatives(label, counts)
    for field in ("town_hall", "army_capacity", "spell_capacity", "cc_troop_capacity", "cc_spell_capacity"):
        if getattr(army, field) < 0:
            errors.append(f"{field} is negative ({getattr(army, field)})")

    troop_space = _space("Troop", army.troops, troops_data, errors)
    spell_space = _space("Spell", army.spells, spells_data, errors)
    cc_troop_space = _space("Clan Castle troop", army.cc_troops, troops_data, errors)
    cc_spell_space = _space("Clan Castle spell", army.cc_spells, spells_data, errors)

    for name, n in Counter(army.heroes_available).items():
        if n > 1:
            errors.append(f"Hero '{name}' is listed {n} times")
    for name in dict.fromkeys(army.heroes_available):
        if name not in heroes_data:
            errors.append(f"Hero '{name}' is not in game data")

    # min_th applies to main troops, spells and heroes; not to donated Clan Castle contents.
    for label, names, data in (("Troop", army.troops, troops_data), ("Spell", army.spells, spells_data),
                               ("Hero", list(dict.fromkeys(army.heroes_available)), heroes_data)):
        for name in names:
            min_th = data.get(name, {}).get("min_th")
            if min_th is not None and army.town_hall < int(min_th):
                errors.append(f"{label} '{name}' needs Town Hall {min_th}; army is Town Hall {army.town_hall}")

    if troop_space > army.army_capacity:
        errors.append(f"Troops use {troop_space} housing space; army capacity is {army.army_capacity}")
    if spell_space > army.spell_capacity:
        errors.append(f"Spells use {spell_space} space; spell capacity is {army.spell_capacity}")
    if cc_troop_space > army.cc_troop_capacity:
        errors.append(f"Clan Castle troops use {cc_troop_space} space; Clan Castle troop capacity is {army.cc_troop_capacity}")
    if cc_spell_space > army.cc_spell_capacity:
        errors.append(f"Clan Castle spells use {cc_spell_space} space; Clan Castle spell capacity is {army.cc_spell_capacity}")

    errors += _rules_2_1(army, heroes_data)
    provisional = not (gamedata.info()["verified"] and gameconfig.info()["verified"])
    return ValidatorResult(passed=not errors, errors=errors, provisional=provisional)


def all_heroes(army: ArmyInput) -> list[str]:
    """Heroes available for the attack: heroes_available plus non-upgrading loadout heroes."""
    names = list(dict.fromkeys(army.heroes_available))
    for h in army.hero_loadout:
        if not h.upgrading and h.name not in names:
            names.append(h.name)
    return [n for n in names if not any(h.name == n and h.upgrading for h in army.hero_loadout)]


def _rules_2_1(army: ArmyInput, heroes_data: dict) -> list[str]:
    """WARROOM_RULES 2.1 c, e, f, g, h (+ 9.3 when max levels are configured)."""
    errs: list[str] = []
    max_heroes = int(gameconfig.get("battle", "max_heroes", default=4))
    max_eq = int(gameconfig.get("battle", "max_equipment_per_hero", default=2))
    sieges = gameconfig.get("siege_machines", default=[]) or []
    # c: siege
    if army.siege is not None:
        if not army.has_workshop:
            errs.append(f"R2.1-c: siege machine '{army.siege.type}' needs a Workshop")
        if army.cc_troop_capacity <= 0:
            errs.append(f"R2.1-c: siege machine '{army.siege.type}' needs a Clan Castle")
        if sieges and army.siege.type not in sieges:
            errs.append(f"R2.1-c: siege machine '{army.siege.type}' is not in game constants")
    # f: upgrading heroes
    for h in army.hero_loadout:
        if h.upgrading and h.name in army.heroes_available:
            errs.append(f"R2.1-f: hero '{h.name}' is upgrading and not available")
    # e: max heroes
    heroes = all_heroes(army)
    if len(heroes) > max_heroes:
        errs.append(f"R2.1-e: {len(heroes)} heroes in the loadout; max is {max_heroes}")
    for h in army.hero_loadout:
        if h.name not in heroes_data:
            errs.append(f"R2.1-e: hero '{h.name}' is not in game data")
    # g: levels must not exceed the player's current levels
    levels = {**army.troop_levels, **army.spell_levels,
              **{h.name: h.level for h in army.hero_loadout if h.level is not None}}
    if army.siege is not None and army.siege.level is not None:
        levels[army.siege.type] = army.siege.level
    for name, lvl in levels.items():
        have = army.player_levels.get(name)
        if have is None:
            errs.append(f"R2.1-g: level {lvl} given for '{name}' but the player's current level is unknown")
        elif lvl > have:
            errs.append(f"R2.1-g: '{name}' level {lvl} exceeds the player's level {have}")
    # 9.3: Town Hall caps when configured
    caps = (gameconfig.get("max_levels_by_th", default={}) or {}).get(str(army.town_hall), {})
    for name, lvl in levels.items():
        if name in caps and lvl > int(caps[name]):
            errs.append(f"R9.3: '{name}' level {lvl} exceeds the Town Hall {army.town_hall} max {caps[name]}")
    # h: equipment unlocked and assigned to that hero
    for h in army.hero_loadout:
        if len(h.equipment) > max_eq:
            errs.append(f"R2.1-h: hero '{h.name}' has {len(h.equipment)} equipment; max {max_eq}")
        unlocked = set(army.unlocked_equipment.get(h.name, []))
        for eq in h.equipment:
            if eq not in unlocked:
                errs.append(f"R2.1-h: equipment '{eq}' is not unlocked for hero '{h.name}'")
        if len(set(h.equipment)) != len(h.equipment):
            errs.append(f"R2.1-h: hero '{h.name}' has duplicate equipment")
    return errs


def validate_plan_against_army(plan: AttackPlan, army: ArmyInput) -> ValidatorResult:
    errors: list[str] = []
    pools = (("troops_used", "troops", "Troop"), ("spells_used", "spells", "Spell"),
             ("cc_troops_used", "cc_troops", "Clan Castle troop"), ("cc_spells_used", "cc_spells", "Clan Castle spell"))
    for used_field, have_field, label in pools:
        used = getattr(plan, used_field) or {}
        have = getattr(army, have_field) or {}
        errors += _negatives(f"Planned {label.lower()}", used)
        for name, n in used.items():
            if n > have.get(name, 0):
                errors.append(f"Plan uses {n} {label.lower()} '{name}' but the army has {have.get(name, 0)}")
    for name, n in Counter(plan.heroes_used).items():
        if n > 1:
            errors.append(f"Plan lists hero '{name}' {n} times")
    available = all_heroes(army)
    for name in dict.fromkeys(plan.heroes_used):
        if name not in available:
            errors.append(f"Plan uses hero '{name}' who is not available")
    if plan.siege_used and (army.siege is None or army.siege.type != plan.siege_used):
        errors.append(f"Plan uses siege machine '{plan.siege_used}' which the army does not have")
    return ValidatorResult(passed=not errors, errors=errors,
                           provisional=not (gamedata.info()["verified"] and gameconfig.info()["verified"]))
