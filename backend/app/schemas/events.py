"""Agent events and override records (spec 7.2)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel


# ---------------------------------------------------------------- 7.2 Events and overrides
EventStatus = Literal["started", "completed", "passed", "failed", "revision_requested", "info"]
OverrideAction = Literal["reject_plan", "edit_army", "edit_detection", "rerun_critic", "lock_builder",
                         "budget_override", "approve_plan", "edit_drop", "edit_grid", "toggle_rule"]


class AgentEvent(BaseModel):
    run_id: str
    agent: str   # intake|scout|tactician|validator|critic|reviewer|village|override
    status: EventStatus
    summary: str
    payload: Optional[dict] = None
    ts: float


class OverrideRecord(BaseModel):
    run_id: Optional[str] = None          # None for village-scoped overrides
    action: OverrideAction
    detail: dict                          # the validated detail model, dumped
    ts: float


__all__ = [
    "EventStatus",
    "OverrideAction",
    "AgentEvent",
    "OverrideRecord",
]
