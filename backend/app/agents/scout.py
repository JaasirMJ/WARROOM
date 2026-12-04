"""Scout agent (spec 8.7). SCOUT_MODE=llm is the MVP; yolo/hybrid are Part B and
fall back to llm with a note until the detector exists (13.6)."""
from __future__ import annotations

from collections import Counter
from typing import Any

from .. import config
from ..constants import ALL_CLASSES
from ..cost import CostTracker
from ..llm import call_and_validate
from ..prompts import SCOUT_SYSTEM
from ..schemas import BaseMap, RawScoutOutput

DOWNGRADE_NOTE = "Model-confirmed statuses downgraded to estimated; only human edits are confirmed"
YOLO_FALLBACK_NOTE = "YOLO unavailable, used LLM Scout"
SCOUT_USER = "Analyze this village screenshot and call submit_scout."


def parse_scout(data: dict, provider: str) -> BaseMap:
    raw = RawScoutOutput.model_validate(data)
    source = "simulated" if provider == "mock" else "screenshot"
    assumptions = list(raw.assumptions)
    missing = list(raw.missing_info)
    kept: list[dict[str, Any]] = []
    downgraded = False
    for d in raw.detections:
        t = d.type.strip().lower()
        if "trap" in t:                     # 1. traps are hidden; never reported
            continue
        if t not in ALL_CLASSES:            # 2. unknown types dropped
            continue
        status = d.status if d.status in ("estimated", "unknown", "confirmed") else "estimated"
        if status == "confirmed":           # 4. only humans confirm
            status, downgraded = "estimated", True
        kept.append({"id": d.id or t, "type": t, "x": d.x, "y": d.y, "level": d.level,
                     "confidence": d.confidence, "status": status, "source": source})  # 3. provenance
    if downgraded:
        assumptions.append(DOWNGRADE_NOTE)
    # 5. unique ids: rename duplicates/blank to type_N
    seen: Counter = Counter()
    counts: Counter = Counter()
    for k in kept:
        seen[k["id"]] += 1
    used: set[str] = set()
    for k in kept:
        if seen[k["id"]] > 1 or k["id"] in used:
            while True:
                counts[k["type"]] += 1
                new = f"{k['type']}_{counts[k['type']]}"
                if new not in used and seen[new] == 0:
                    break
            k["id"] = new
        used.add(k["id"])
    image_ok = raw.image_ok
    if not kept:
        image_ok = False
        missing.append("No buildings were detected. Upload a clearer, uncropped screenshot or tag buildings manually.")
    grid = None
    if raw.grid:                                   # model-estimated village corners (RULES 0.1)
        grid = {**{k: raw.grid.get(k) for k in ("top", "right", "bottom", "left")}, "source": source}
        assumptions.append("Grid corners estimated by the Scout; correct them by clicking the 4 corners if markers look off")
    return BaseMap.model_validate({          # 7. strict validation (bad coords fail -> retry)
        "image_ok": image_ok, "detections": kept, "missing_info": missing,
        "assumptions": assumptions, "scout_mode": "mock" if provider == "mock" else "llm",   # 6.
        "grid": grid,
    })


def run(image_bytes: bytes, media_type: str, tracker: CostTracker) -> BaseMap:
    s = config.settings()
    fallback = s.scout_mode in ("yolo", "hybrid")   # detector is Part B (T4); never fail silently
    base = call_and_validate(
        "scout", lambda d: parse_scout(d, s.llm_provider),
        system=SCOUT_SYSTEM, user=SCOUT_USER, tracker=tracker,
        tool_schema=RawScoutOutput.model_json_schema(),
        image_bytes=image_bytes, media_type=media_type,
    )
    if fallback:
        base.assumptions.append(YOLO_FALLBACK_NOTE)
    return base
