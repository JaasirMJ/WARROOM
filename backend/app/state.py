"""In-memory run and scan stores (spec 8.5). Lost on restart (documented)."""
from __future__ import annotations

import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional

from . import config
from .cost import CostTracker
from .schemas import (AdviceReport, ArmyInput, AttackPlan, BaseMap, CostSummary, CriticVerdict, FinalReport, Objection,
                      RunState, UserRule, ValidatorResult, VerifierReport)


@dataclass
class RunContext:
    run_id: str
    base: BaseMap
    army: ArmyInput
    tracker: CostTracker
    user_rules: list[UserRule] = field(default_factory=list)
    scan_id: Optional[str] = None
    state: RunState = "running"
    plan: Optional[AttackPlan] = None
    verdict: Optional[CriticVerdict] = None
    plan_result: Optional[ValidatorResult] = None
    army_result: Optional[ValidatorResult] = None
    report: Optional[FinalReport] = None
    error: Optional[str] = None
    attempts: int = 0
    advice: Optional[AdviceReport] = None
    mode: str = "war"
    verifier: Optional[VerifierReport] = None
    objections: list[Objection] = field(default_factory=list)
    rounds: int = 0
    human_decision: Optional[str] = None


@dataclass
class ScanRecord:
    scan_id: str
    png_bytes: bytes
    width: int
    height: int
    base_map: BaseMap
    cost_summary: CostSummary
    ts: float = field(default_factory=time.time)


_runs_lock = threading.Lock()
_runs: dict[str, RunContext] = {}
_scans_lock = threading.Lock()
_scans: "OrderedDict[str, ScanRecord]" = OrderedDict()


def put_run(ctx: RunContext) -> None:
    with _runs_lock:
        _runs[ctx.run_id] = ctx


def get_run(run_id: str) -> Optional[RunContext]:
    with _runs_lock:
        return _runs.get(run_id)


def all_runs() -> list[RunContext]:
    with _runs_lock:
        return list(_runs.values())


def put_scan(rec: ScanRecord) -> None:
    limit = max(1, config.settings().max_stored_scans)
    with _scans_lock:
        _scans[rec.scan_id] = rec
        while len(_scans) > limit:
            _scans.popitem(last=False)   # evict oldest


def get_scan(scan_id: str) -> Optional[ScanRecord]:
    with _scans_lock:
        return _scans.get(scan_id)


def reset() -> None:
    with _runs_lock:
        _runs.clear()
    with _scans_lock:
        _scans.clear()
