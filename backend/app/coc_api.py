"""Official Clash of Clans API client (WARROOM_RULES 14). Read-only.

Needs COC_API_TOKEN (create one at developer.clashofclans.com for your machine's public IP).
Used for: player levels (troops, spells, heroes, equipped hero equipment), Town Hall level and
current war state/times. The API does not provide enemy layouts or upgrade timers.
Values from here are labelled source="api".
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Callable, Optional

BASE = "https://api.clashofclans.com/v1"
Opener = Callable[[urllib.request.Request, float], bytes]


class CocApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _default_open(req: urllib.request.Request, timeout: float) -> bytes:
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https host)
        return resp.read()


_opener: Opener = _default_open


def set_opener(fn: Opener) -> None:
    """Tests inject a fake transport here."""
    global _opener
    _opener = fn


def token() -> str:
    return os.environ.get("COC_API_TOKEN", "").strip()


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower().replace(".", "")).strip("_")


def unit_name(group: str, name: str) -> str:
    """API display name -> WARROOM game-data key. The API calls spells "Rage Spell"; game data says "rage"."""
    key = norm(name)
    if group == "spells" and key.endswith("_spell"):
        key = key[: -len("_spell")]
    return key


def norm_tag(tag: str) -> str:
    tag = tag.strip().upper()
    if not re.fullmatch(r"#?[0-9A-Z]{3,15}", tag):
        raise CocApiError(422, "Invalid tag (use the # tag from the game, e.g. #2PP)")
    return tag if tag.startswith("#") else "#" + tag


def _error_message(e: urllib.error.HTTPError) -> str:
    """The API answers 403 both for a token used from the wrong IP and for a clan with a private war log;
    its JSON body says which ("accessDenied.invalidIp" vs "accessDenied")."""
    reason = ""
    try:
        body = e.read() if e.fp is not None else b""
        reason = str(json.loads(body.decode("utf-8") or "{}").get("reason", ""))
    except (ValueError, OSError):
        pass
    if e.code == 403:
        if reason == "accessDenied":
            return "Access denied: this clan's war log is private (make it public in clan settings)"
        return "Token rejected (check the token's allowed IP)"
    return {404: "Not found (check the tag)", 429: "Clash of Clans API rate limit",
            503: "Clash of Clans API in maintenance"}.get(e.code, f"API error {e.code}")


def _get(path: str) -> dict:
    if not token():
        raise CocApiError(503, "COC_API_TOKEN is not set; create a token at developer.clashofclans.com")
    req = urllib.request.Request(BASE + path, headers={"Authorization": f"Bearer {token()}", "Accept": "application/json"})
    try:
        return json.loads(_opener(req, 15.0).decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise CocApiError(e.code, _error_message(e))
    except (urllib.error.URLError, TimeoutError):
        raise CocApiError(502, "Could not reach the Clash of Clans API")


def player(tag: str) -> dict:
    """Player levels mapped into WARROOM names (snake_case)."""
    data = _get("/players/" + urllib.parse.quote(norm_tag(tag)))
    levels: dict[str, int] = {}
    for group in ("troops", "spells", "heroes"):
        for u in data.get(group, []) or []:
            if u.get("village", "home") == "home" and "level" in u:
                levels[unit_name(group, u["name"])] = int(u["level"])
    equipped = {norm(h["name"]): [norm(e["name"]) for e in h.get("equipment", []) or []]
                for h in data.get("heroes", []) or [] if h.get("village", "home") == "home"}
    for e in data.get("heroEquipment", []) or []:
        if "level" in e:
            levels[norm(e["name"])] = int(e["level"])
    return {"tag": data.get("tag"), "name": data.get("name"), "town_hall": data.get("townHallLevel"),
            "player_levels": levels, "equipped": equipped, "source": "api",
            "note": "Equipment shown is what each hero has equipped now; the API does not list per-hero unlocks."}


def _ts(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    return datetime.strptime(s, "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=timezone.utc)


def current_war(clan_tag: str, now: Optional[datetime] = None) -> dict:
    data = _get("/clans/" + urllib.parse.quote(norm_tag(clan_tag)) + "/currentwar")
    now = now or datetime.now(timezone.utc)
    state = data.get("state", "notInWar")
    out = {"state": state, "war_windows": [], "source": "api"}
    start, end = _ts(data.get("startTime")), _ts(data.get("endTime"))
    if state in ("preparation", "inWar") and start and end:
        s = max(0, int((start - now).total_seconds() // 60))
        e = max(s + 1, int((end - now).total_seconds() // 60))
        out["war_windows"].append({"start": s, "end": e, "label": "war Battle Day (api)"})
        out["war_state"] = "preparation" if state == "preparation" else "battle"
    return out


def cwl_state(clan_tag: str) -> dict:
    data = _get("/clans/" + urllib.parse.quote(norm_tag(clan_tag)) + "/currentwar/leaguegroup")
    return {"state": data.get("state"), "season": data.get("season"), "source": "api",
            "note": "Enter CWL battle-day windows on the Village page; the league group does not give per-day times."}
