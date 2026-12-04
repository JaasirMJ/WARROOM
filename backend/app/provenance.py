"""Server-side provenance normalization (spec 8.11, R1). The client can never relabel provenance."""
from __future__ import annotations

from typing import Optional

from .schemas import BaseMap, Detection
from .state import ScanRecord


def _key(d: Detection) -> tuple:
    return (d.id, d.type, d.x, d.y, d.level)


def as_manual(d: Detection) -> Detection:
    return d.model_copy(update={"source": "manual", "status": "confirmed", "confidence": 1.0})


def normalize(base_map: BaseMap, scan: Optional[ScanRecord]) -> BaseMap:
    if scan is None:
        return base_map.model_copy(update={
            "detections": [as_manual(d) for d in base_map.detections], "scout_mode": "manual"})
    stored = {_key(d): d for d in scan.base_map.detections}
    out = []
    for d in base_map.detections:
        orig = stored.get(_key(d))
        if orig is not None:
            out.append(d.model_copy(update={"source": orig.source, "status": orig.status,
                                            "confidence": orig.confidence}))
        else:
            out.append(as_manual(d))
    return base_map.model_copy(update={"detections": out, "scout_mode": scan.base_map.scout_mode})
