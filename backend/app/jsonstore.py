"""Locked, atomic JSON persistence (spec 8.1)."""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger(__name__)
_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()


def lock_for(path: Path | str) -> threading.RLock:
    key = str(Path(path).resolve())
    with _locks_guard:
        if key not in _locks:
            _locks[key] = threading.RLock()
        return _locks[key]


def read_json(path: Path | str, default: Any) -> Any:
    path = Path(path)
    with lock_for(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError:
            return default
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            log.warning("Corrupt or unreadable JSON at %s; using default", path)
            return default


def write_json(path: Path | str, obj: Any) -> None:
    path = Path(path)
    with lock_for(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(obj, fh, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def append_json_list(path: Path | str, item: Any, max_items: Optional[int] = None) -> None:
    """Read-modify-write under the same lock; keeps only the newest max_items entries."""
    with lock_for(path):
        data = read_json(path, [])
        if not isinstance(data, list):
            data = []
        data.append(item)
        if max_items is not None and len(data) > max_items:
            data = data[-max_items:]
        write_json(path, data)
