"""Game-data loaders (spec 12.1). Values are never invented in code."""
from __future__ import annotations

from typing import Optional

from . import config
from .jsonstore import read_json

FILES = {"troops": "troops.json", "spells": "spells.json", "heroes": "heroes.json"}


def _load(kind: str) -> dict:
    data = read_json(config.settings().game_data_dir / FILES[kind], {})
    return data if isinstance(data, dict) else {}


def troops() -> dict[str, dict]:
    return _load("troops").get("troops", {}) or {}


def spells() -> dict[str, dict]:
    return _load("spells").get("spells", {}) or {}


def heroes() -> dict[str, dict]:
    return _load("heroes").get("heroes", {}) or {}


def info() -> dict:
    """{version, verified}: verified only if every game-data file AND config/game_constants.json
    exist and say verified: true."""
    from . import gameconfig
    docs = [_load(k) for k in FILES] + [gameconfig.load()]
    verified = all(bool(d) and d.get("verified") is True for d in docs)
    versions = sorted({str(d.get("version")) for d in docs if d.get("version")})
    version: Optional[str] = "+".join(versions) if versions else None
    return {"version": version, "verified": verified}
