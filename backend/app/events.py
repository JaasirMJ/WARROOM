"""Thread-safe agent event log (spec 8.5)."""
from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Optional

from . import config
from .schemas import AgentEvent, EventStatus

_lock = threading.Lock()
_events: dict[str, list[AgentEvent]] = defaultdict(list)


def emit(run_id: str, agent: str, status: EventStatus, summary: str, payload: Optional[dict] = None) -> AgentEvent:
    ev = AgentEvent(run_id=run_id, agent=agent, status=status, summary=summary,
                    payload=payload, ts=time.time())
    with _lock:
        log = _events[run_id]
        log.append(ev)
        cap = config.settings().max_events_per_run
        if len(log) > cap:
            del log[: len(log) - cap]        # keep the newest events
    return ev


def get_events(run_id: str) -> list[AgentEvent]:
    with _lock:
        return list(_events.get(run_id, []))


def reset() -> None:
    with _lock:
        _events.clear()
