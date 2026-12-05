"""Turn official Clash of Clans API data into WARROOM inputs (WARROOM_RULES 14).

Three read-only lookups, all labelled source="api":
  * army_fill(player_tag)   -> Town Hall, heroes, hero equipment and unit levels for the Battle army form;
  * village_fill(clan_tag)  -> war, CWL and Raid Weekend windows (minutes from now) and the gold pass end;
  * war_roster(clan_tag)    -> both line-ups of the current war or CWL round, and every attack so far
                               in the shape POST /war/score expects.

The API has no base layouts, builder timers, resources or army compositions, so those stay user input.
Nothing here is guessed: a value the API does not return is left out and the reason is put in `notes`.
"""
from __future__ import annotations

import urllib.parse
from datetime import datetime, timezone
from typing import Any, Optional

from . import coc_api
from .coc_api import _ts, norm, norm_tag, unit_name

MAX_CWL_WAR_LOOKUPS = 28          # 7 rounds x 4 wars: the most a league group can have


def _q(tag: str) -> str:
    return urllib.parse.quote(norm_tag(tag))


def _minutes(t: Optional[datetime], now: datetime) -> Optional[int]:
    return None if t is None else max(0, int((t - now).total_seconds() // 60))


# ---------------------------------------------------------------- army
def army_fill(player_tag: str) -> dict[str, Any]:
    p = coc_api._get("/players/" + _q(player_tag))
    home = [h for h in p.get("heroes", []) or [] if h.get("village", "home") == "home"]
    levels: dict[str, int] = {}
    for group in ("troops", "spells", "heroes"):
        for u in p.get(group, []) or []:
            if u.get("village", "home") == "home" and "level" in u:
                levels[unit_name(group, u["name"])] = int(u["level"])
    for e in p.get("heroEquipment", []) or []:
        if "level" in e:
            levels[norm(e["name"])] = int(e["level"])
    loadout = [{"name": norm(h["name"]), "level": h.get("level"),
                "equipment": [norm(e["name"]) for e in h.get("equipment", []) or []], "upgrading": False}
               for h in home]
    clan = p.get("clan") or {}
    league = p.get("league") or p.get("leagueTier") or {}
    profile = {"exp_level": p.get("expLevel"), "trophies": p.get("trophies"), "best_trophies": p.get("bestTrophies"),
               "war_stars": p.get("warStars"), "league": league.get("name"), "role": p.get("role"),
               "war_preference": p.get("warPreference"),
               "clan": {"tag": clan.get("tag"), "name": clan.get("name"), "level": clan.get("clanLevel")} if clan else None}
    return {
        "source": "api", "tag": p.get("tag"), "name": p.get("name"), "town_hall": p.get("townHallLevel"),
        "profile": profile,
        "heroes_available": [h["name"] for h in loadout],
        "hero_display_names": [h["name"] for h in home],
        "hero_loadout": loadout, "player_levels": levels,
        # what a hero has equipped right now is unlocked for that hero (R2.1-h); the API has no per-hero unlock list
        "unlocked_equipment": {h["name"]: list(h["equipment"]) for h in loadout},
        "notes": ["The API gives levels, not your army composition: add troop and spell counts yourself.",
                  "The API cannot tell if a hero is upgrading: remove heroes that are asleep.",
                  "Only the equipment each hero wears now is known; swapping in other equipment needs a manual edit."],
    }


# ---------------------------------------------------------------- windows
def _war_window(war: dict, now: datetime, label: str) -> Optional[dict]:
    start, end = _ts(war.get("startTime")), _ts(war.get("endTime"))
    if war.get("state") not in ("preparation", "inWar") or not start or not end or end <= now:
        return None
    s = _minutes(start, now) or 0
    return {"start": s, "end": max(s + 1, _minutes(end, now) or 0), "label": label}


def _cwl_wars(clan_tag: str) -> list[dict]:
    """This clan's war in every CWL round that has started (the API returns '#0' for rounds not drawn yet)."""
    try:
        group = coc_api._get("/clans/" + _q(clan_tag) + "/currentwar/leaguegroup")
    except coc_api.CocApiError as exc:
        if exc.status == 404:              # not in CWL right now
            return []
        raise
    mine, lookups = [], 0
    own = norm_tag(clan_tag)
    for rnd in group.get("rounds", []) or []:
        for war_tag in rnd.get("warTags", []) or []:
            if war_tag == "#0" or lookups >= MAX_CWL_WAR_LOOKUPS:
                continue
            lookups += 1
            war = coc_api._get("/clanwarleagues/wars/" + urllib.parse.quote(war_tag))
            if own in ((war.get("clan") or {}).get("tag"), (war.get("opponent") or {}).get("tag")):
                mine.append(war)
                break
    return mine


def village_fill(clan_tag: str, now: Optional[datetime] = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    notes: list[str] = []
    out: dict[str, Any] = {"source": "api", "war_state": "none", "war_start_in_minutes": None, "war_end_in_minutes": None,
                           "cwl_windows": [], "raid_windows": [], "gold_pass_ends_in_minutes": None, "notes": notes}
    war = coc_api._get("/clans/" + _q(clan_tag) + "/currentwar")
    w = _war_window(war, now, "war Battle Day (api)")
    if w:
        out.update(war_start_in_minutes=w["start"], war_end_in_minutes=w["end"],
                   war_state="preparation" if war.get("state") == "preparation" else "battle")
    else:
        notes.append(f"No regular war in preparation or battle (state: {war.get('state', 'unknown')}).")
    for cw in _cwl_wars(clan_tag):
        win = _war_window(cw, now, "CWL battle day (api)")
        if win:
            out["cwl_windows"].append(win)
    if not out["cwl_windows"]:
        notes.append("No upcoming CWL battle days for this clan.")
    raids = coc_api._get("/clans/" + _q(clan_tag) + "/capitalraidseasons?limit=1").get("items", []) or []
    if raids and raids[0].get("state") == "ongoing":
        end = _ts(raids[0].get("endTime"))
        if end and end > now:
            out["raid_windows"].append({"start": 0, "end": max(1, _minutes(end, now) or 0), "label": "Raid Weekend (api)"})
    if not out["raid_windows"]:
        notes.append("No Raid Weekend in progress (the API only reports raids that have started).")
    gp_end = _ts(coc_api._get("/goldpass/seasons/current").get("endTime"))
    out["gold_pass_ends_in_minutes"] = _minutes(gp_end, now)
    return out


# ---------------------------------------------------------------- war roster
def _side(c: dict) -> dict:
    return {"tag": c.get("tag"), "name": c.get("name"), "stars": c.get("stars", 0),
            "destruction": round(float(c.get("destructionPercentage", 0.0)), 2), "attacks": c.get("attacks", 0)}


def _members(c: dict) -> list[dict]:
    rows = []
    for m in sorted(c.get("members", []) or [], key=lambda m: m.get("mapPosition", 0)):
        best = m.get("bestOpponentAttack") or {}
        rows.append({"tag": m.get("tag"), "name": m.get("name"), "town_hall": m.get("townhallLevel"),
                     "map_position": m.get("mapPosition"), "attacks_used": len(m.get("attacks", []) or []),
                     "best_attack_against": ({"stars": best.get("stars", 0), "destruction": best.get("destructionPercentage", 0)}
                                             if best else None)})
    return rows


def _attacks(us: dict, them: dict) -> list[dict]:
    """Every attack as {attacker, side, target_base, stars, destruction}; target_base is the defender's map position."""
    pos = {m.get("tag"): m.get("mapPosition") for c in (us, them) for m in c.get("members", []) or []}
    out = []
    for side, clan in (("us", us), ("them", them)):
        for m in clan.get("members", []) or []:
            for a in m.get("attacks", []) or []:
                out.append({"attacker": m.get("name") or m.get("tag"), "side": side,
                            "target_base": str(pos.get(a.get("defenderTag"), a.get("defenderTag"))),
                            "stars": int(a.get("stars", 0)), "destruction": float(a.get("destructionPercentage", 0)),
                            "order": a.get("order", 0)})
    return [{k: v for k, v in a.items() if k != "order"} for a in sorted(out, key=lambda a: a["order"])]


def war_roster(clan_tag: str) -> dict[str, Any]:
    war, kind = coc_api._get("/clans/" + _q(clan_tag) + "/currentwar"), "war"
    if war.get("state") not in ("preparation", "inWar", "warEnded"):
        live = [w for w in _cwl_wars(clan_tag) if w.get("state") in ("preparation", "inWar")]
        if not live:
            return {"source": "api", "kind": None, "state": war.get("state", "notInWar"),
                    "notes": ["The clan is not in a war or CWL round right now (or its war log is private)."]}
        war, kind = live[0], "cwl"
    us, them = war.get("clan") or {}, war.get("opponent") or {}
    if norm_tag(clan_tag) == them.get("tag"):    # CWL wars list the two clans in either order
        us, them = them, us
    return {"source": "api", "kind": kind, "state": war.get("state"), "team_size": war.get("teamSize"),
            "attacks_per_member": war.get("attacksPerMember", 1 if kind == "cwl" else 2),
            "us": _side(us), "them": _side(them), "our_members": _members(us), "opponents": _members(them),
            "attacks": _attacks(us, them), "notes": []}
