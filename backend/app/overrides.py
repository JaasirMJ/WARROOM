"""Override log (spec 8.12). Every override is appended to DATA_DIR/overrides.json."""
from __future__ import annotations

import time
from typing import Optional

from . import config
from .jsonstore import append_json_list, read_json
from .schemas import OverrideAction, OverrideRecord


def _path():
    return config.settings().data_dir / "overrides.json"


def log_override(action: OverrideAction, detail: dict, run_id: Optional[str] = None) -> OverrideRecord:
    rec = OverrideRecord(run_id=run_id, action=action, detail=detail, ts=time.time())
    append_json_list(_path(), rec.model_dump(), max_items=config.settings().max_log_entries)
    return rec


def list_overrides(run_id: Optional[str] = None) -> list[OverrideRecord]:
    raw = read_json(_path(), [])
    out = []
    for item in raw if isinstance(raw, list) else []:
        try:
            rec = OverrideRecord.model_validate(item)
        except Exception:
            continue
        if run_id is None or rec.run_id == run_id:
            out.append(rec)
    return out
