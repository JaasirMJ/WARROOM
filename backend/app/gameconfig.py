"""Game constants loader (WARROOM_RULES [CONFIG] values). Never hard-code these in agents."""
from __future__ import annotations

import os
from pathlib import Path

from . import config
from .jsonstore import read_json


def path() -> Path:
    raw = os.environ.get("GAME_CONSTANTS_PATH", "").strip()
    p = Path(raw) if raw else config.REPO_ROOT / "config" / "game_constants.json"
    return p if p.is_absolute() else config.REPO_ROOT / p


def load() -> dict:
    data = read_json(path(), {})
    return data if isinstance(data, dict) else {}


def get(*keys, default=None):
    cur = load()
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur


def info() -> dict:
    d = load()
    return {"version": d.get("version"), "verified": d.get("verified") is True}


def grid_size() -> int:
    return int(get("grid", "size", default=44))


def timer_seconds() -> int:
    return int(get("battle", "timer_seconds", default=180))
