"""Run memory (spec 8.10, WARROOM_RULES 12.3).

DATA_DIR/runs.json: one entry per run with base signature (defense counts), army, plan summary,
entry, attack style, status and the user's reported outcome (stars, destruction %, what failed).
Similarity uses COUNTS of key defenses at the same Town Hall; it is never called "the same layout".
Outcomes are only what the user reports; nothing is invented.
"""
from __future__ import annotations

import time
from typing import Optional

from . import config
from .constants import KEY_TYPES
from .jsonstore import lock_for, read_json, write_json
from .schemas import BaseMap, HistoryItem, SimilarRun


def _path():
    return config.settings().data_dir / "runs.json"


def _load() -> list[dict]:
    data = read_json(_path(), [])
    return data if isinstance(data, list) else []


def signature(base: BaseMap) -> dict[str, int]:
    sig = {t: 0 for t in KEY_TYPES}
    for d in base.detections:
        if d.status != "unknown" and d.type in sig:
            sig[d.type] += 1
    return sig


def distance(a: dict, b: dict) -> int:
    return sum(abs(int(a.get(t, 0)) - int(b.get(t, 0))) for t in KEY_TYPES)


def save_run(ctx, report) -> None:
    plan = report.plan
    entry = {
        "run_id": ctx.run_id, "ts": time.time(), "th": ctx.army.town_hall, "sig": signature(ctx.base),
        "mode": getattr(report, "mode", None), "army": {"troops": ctx.army.troops, "spells": ctx.army.spells},
        "plan": plan.summary if plan else None, "entry_label": plan.entry.label if plan else "",
        "attack_style": plan.attack_style if plan else "", "status": report.status, "outcome": None,
        "stars": None, "destruction": None, "what_failed": "",
    }
    with lock_for(_path()):
        runs = _load()
        old = next((r for r in runs if r.get("run_id") == ctx.run_id), None)
        if old is not None:
            # A re-check of the same run must never erase what the user reported (outcome fields),
            # and a withheld plan keeps the last known plan details.
            for k in ("outcome", "stars", "destruction", "what_failed"):
                entry[k] = old.get(k, entry[k])
            if plan is None:
                for k in ("plan", "entry_label", "attack_style"):
                    entry[k] = old.get(k) or entry[k]
        runs = [r for r in runs if r.get("run_id") != ctx.run_id] + [entry]
        runs = runs[-config.settings().max_log_entries:]          # bounded file
        write_json(_path(), runs)


def set_outcome(run_id: str, text: str = "", stars: Optional[int] = None, destruction: Optional[float] = None,
                what_failed: str = "") -> bool:
    with lock_for(_path()):
        runs = _load()
        for r in runs:
            if r.get("run_id") == run_id:
                if text:
                    r["outcome"] = text
                if stars is not None:
                    r["stars"] = stars
                if destruction is not None:
                    r["destruction"] = destruction
                if what_failed:
                    r["what_failed"] = what_failed
                write_json(_path(), runs)
                return True
    return False


def outcome_label(r: dict) -> Optional[str]:
    parts = []
    if r.get("stars") is not None:
        parts.append(f"{r['stars']} star(s)")
    if r.get("destruction") is not None:
        parts.append(f"{r['destruction']:.0f}%")
    if r.get("what_failed"):
        parts.append(f"failed: {r['what_failed']}")
    if r.get("outcome"):
        parts.append(r["outcome"])
    return ", ".join(parts) or None


def similar(th: int, base: BaseMap, k: int = 2, max_dist: int = 2, exclude: Optional[str] = None) -> list[dict]:
    sig = signature(base)
    out = []
    for r in _load():
        if r.get("run_id") == exclude or r.get("th") != th:
            continue
        d = distance(sig, r.get("sig", {}))
        if d <= max_dist:
            out.append(SimilarRun(run_id=r["run_id"], ts=r.get("ts", 0), th=r["th"], distance=d,
                                  entry_label=r.get("entry_label", ""), outcome=outcome_label(r)).model_dump()
                       | {"stars": r.get("stars"), "destruction": r.get("destruction"),
                          "what_failed": r.get("what_failed", ""), "attack_style": r.get("attack_style", "")})
    out.sort(key=lambda x: (x["distance"], -x["ts"]))
    return out[:k]


def history() -> list[HistoryItem]:
    items = [HistoryItem(run_id=r["run_id"], ts=r.get("ts", 0), th=r.get("th", 0), entry_label=r.get("entry_label", ""),
                         status=r.get("status", ""), outcome=outcome_label(r)) for r in _load() if "run_id" in r]
    return sorted(items, key=lambda h: -h.ts)


def line_for(past: dict) -> str:
    return (f"Last time on a base with similar defense counts (TH{past['th']}, entry: {past['entry_label'] or 'n/a'}, "
            f"outcome: {past['outcome'] or 'not reported'})")
