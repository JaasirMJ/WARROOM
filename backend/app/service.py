"""Framework-free endpoint logic (DECISIONS D-01).

`main.py` is a thin FastAPI adapter over these functions. Every behavior in the API
table (spec Section 9) lives here so it can be tested without a web server.
Errors are raised as ApiError(status, message) and mapped to ErrorResponse.
"""
from __future__ import annotations

import json
import logging
import re
import time
import uuid
from typing import Callable, Iterable, Literal, Optional, Union

from . import config, events, gamedata, images, overrides, pipeline, rules, state, video
from .constants import THREAT_TYPES
from .errors import ApiError
from .jsonstore import append_json_list, read_json
from .runner import SHUTDOWN_MSG, reset, shutdown_executor, start_executor, submit, wait  # noqa: F401 (re-exported)
from .agents import advisor, scout
from .cost import BudgetExceeded, CostTracker
from .llm import AgentError, ConfigError
from .provenance import as_manual, normalize
from .schemas import (AdviceReport, ScanLogItem, AgentEvent, AnalyzeRequest, AnalyzeResponse, CostSummary, HealthResponse,
                      LockBuilderLog, OkResponse, OverrideRecord, OverrideResponse, RunStatusResponse, ScoutResponse,
                      ToggleRuleLog, UserRule, VideoFrameInfo, VideoScoutResponse, VillageInput, VillageResponse)
from .village.planner import plan_village
from .village.reviewer import review_village

log = logging.getLogger(__name__)
ScanKind = Literal["image", "video"]
DEMO_NAME = re.compile(r"^[a-z0-9_-]{1,40}$")
SCAN_GONE = "Scan not found (the backend may have restarted); upload the image again"


def _require_llm() -> None:
    err = config.settings().config_error
    if err:
        raise ApiError(503, err)


# ---------------------------------------------------------------- endpoints
def health() -> HealthResponse:
    s = config.settings()
    gd = gamedata.info()
    return HealthResponse(status="ok", llm_provider=s.llm_provider, llm_configured=s.llm_configured,
                          config_error=s.config_error, llm_model=s.llm_model or None,
                          scout_mode=s.scout_mode, yolo_available=False, scout_model=None,
                          game_data_verified=gd["verified"], game_data_version=gd["version"])


def battle_scout(chunks: Iterable[bytes], content_length: Optional[int] = None) -> ScoutResponse:
    _require_llm()
    try:
        img = images.process_upload(chunks, content_length)
    except images.ImageError as exc:
        raise ApiError(exc.status, exc.message)
    scan_id, base, cost = _scout_and_store(img)
    return ScoutResponse(scan_id=scan_id, base_map=base, image_width=img.width, image_height=img.height, cost=cost)


def _scan_log_path():
    return config.settings().data_dir / "scans.json"


def _log_scan(scan_id: str, kind: ScanKind, base, img: images.ProcessedImage) -> None:
    item = ScanLogItem(scan_id=scan_id, ts=time.time(), kind=kind, image_ok=base.image_ok,
                       detections=len(base.detections),
                       threats=sum(1 for d in base.detections if d.type in THREAT_TYPES and d.status != "unknown"),
                       unknown=sum(1 for d in base.detections if d.status == "unknown"),
                       scout_mode=base.scout_mode, width=img.width, height=img.height)
    append_json_list(_scan_log_path(), item.model_dump(exclude={"image_available"}),
                     max_items=config.settings().max_log_entries)


def scan_history(limit: int = 50) -> list[ScanLogItem]:
    """Newest first. `image_available` says whether the image can still be shown (scans live in memory)."""
    rows = read_json(_scan_log_path(), [])
    items = []
    for r in reversed(rows if isinstance(rows, list) else []):
        try:
            item = ScanLogItem.model_validate(r)
        except ValueError:
            continue
        items.append(item.model_copy(update={"image_available": state.get_scan(item.scan_id) is not None}))
        if len(items) >= limit:
            break
    return items


def _scout_and_store(img: images.ProcessedImage, extra_assumption: Optional[str] = None, kind: ScanKind = "image"):
    tracker = CostTracker()
    try:
        base = scout.run(img.png_bytes, "image/png", tracker)
    except ConfigError as exc:
        raise ApiError(503, str(exc))
    except BudgetExceeded as exc:
        raise ApiError(402, f"Scout stopped by the budget: {exc.reason}")
    except AgentError as exc:
        raise ApiError(502, f"The Scout could not read this image: {exc}")
    if extra_assumption:
        base.assumptions.append(extra_assumption)
    cost = tracker.summary().model_copy(update={"includes_scout": True})
    scan_id = uuid.uuid4().hex
    state.put_scan(state.ScanRecord(scan_id=scan_id, png_bytes=img.png_bytes, width=img.width,
                                    height=img.height, base_map=base, cost_summary=cost))
    _log_scan(scan_id, kind, base, img)
    return scan_id, base, cost


def battle_scout_video(chunks: Iterable[bytes], content_length: Optional[int] = None) -> VideoScoutResponse:
    """Video scout (D-16): sharpest distinct frame -> same Scout and scan store as a screenshot."""
    _require_llm()
    try:
        vr = video.process_video(chunks, content_length)
    except images.ImageError as exc:
        raise ApiError(exc.status, exc.message)
    scan_id, base, cost = _scout_and_store(
        vr.image, f"Read from the sharpest video frame at {vr.frame_t_s:.1f}s; buildings outside that frame are not included",
        kind="video")
    return VideoScoutResponse(scan_id=scan_id, base_map=base, image_width=vr.image.width,
                              image_height=vr.image.height, cost=cost, frame_t_s=vr.frame_t_s,
                              duration_s=vr.duration_s, frames_sampled=vr.frames_sampled,
                              frames_distinct=vr.frames_distinct, frame_sharpness=vr.sharpness,
                              candidates=[VideoFrameInfo(t_s=c.t_s, sharpness=c.sharpness) for c in vr.candidates])


def scan_image(scan_id: str) -> bytes:
    rec = state.get_scan(scan_id)
    if rec is None:
        raise ApiError(404, SCAN_GONE)
    return rec.png_bytes


def battle_analyze(req: AnalyzeRequest) -> AnalyzeResponse:
    _require_llm()
    scan = None
    if req.scan_id is not None:
        scan = state.get_scan(req.scan_id)
        if scan is None:
            raise ApiError(404, SCAN_GONE)
    base = normalize(req.base_map, scan)
    tracker = CostTracker.from_summary(scan.cost_summary) if scan else CostTracker()
    if req.budget_override:
        tracker.raise_caps()
    user_rules = req.rules if req.rules is not None else rules.load_rules()
    ctx = state.RunContext(run_id=uuid.uuid4().hex, base=base, army=req.army, tracker=tracker,
                           user_rules=user_rules, scan_id=req.scan_id, mode=req.mode)
    submit(ctx, pipeline.run_battle)
    return AnalyzeResponse(run_id=ctx.run_id)


def _get_run(run_id: str) -> state.RunContext:
    ctx = state.get_run(run_id)
    if ctx is None:
        raise ApiError(404, "Run not found (the backend may have restarted)")
    return ctx


def run_status(run_id: str) -> RunStatusResponse:
    ctx = _get_run(run_id)
    return RunStatusResponse(run_id=run_id, state=ctx.state, report=ctx.report, error=ctx.error)


def run_events(run_id: str) -> list[AgentEvent]:
    _get_run(run_id)
    return events.get_events(run_id)


def run_cost(run_id: str) -> CostSummary:
    return _get_run(run_id).tracker.summary()


def run_override(run_id: str, req) -> OverrideResponse:
    """req is a validated RunOverrideRequest union member."""
    ctx = _get_run(run_id)
    if ctx.state == "running":
        raise ApiError(409, "The run is still in progress; wait for it to finish")
    action = req.action
    if action in ("rerun_critic", "edit_drop", "approve_plan") and ctx.plan is None:
        raise ApiError(409, "This run has no plan")
    if action == "approve_plan":
        if ctx.report is None or ctx.report.plan is None:
            raise ApiError(409, "Only a plan that passed every HARD rule can be approved (R12.2-a)")
        ctx.human_decision = "approved"
        ctx.report = ctx.report.model_copy(update={"human_decision": "approved"})
        overrides.log_override(action, req.detail.model_dump(), run_id)
        events.emit(run_id, "override", "info", "Human approved the plan", {"detail": req.detail.model_dump()})
        return OverrideResponse(run_id=run_id, state=ctx.state)
    plan = ctx.plan
    if action == "edit_drop":
        assert plan is not None
        d = req.detail
        if d.phase >= len(plan.phases) or d.drop >= len(plan.phases[d.phase].drops):
            raise ApiError(422, "No such phase or drop in the plan")
    if action in ("rerun_critic", "reject_plan", "budget_override", "edit_army", "edit_drop", "edit_grid") or \
            (action == "edit_detection" and req.detail.rerun):
        _require_llm()
    detail = req.detail.model_dump()
    fn: Optional[Callable] = None
    if action == "reject_plan":
        reason = req.detail.reason
        fn = lambda c: pipeline.reject_and_replan(c, reason)   # noqa: E731
    elif action == "edit_army":
        ctx.army = req.detail.army
        ctx.army_result = None
        fn = pipeline.run_battle
    elif action == "edit_detection":
        d = req.detail
        dets = list(ctx.base.detections)
        if d.delete_id is not None:
            if not any(x.id == d.delete_id for x in dets):
                raise ApiError(404, f"Detection '{d.delete_id}' not found")
            dets = [x for x in dets if x.id != d.delete_id]
        else:
            forced = as_manual(d.detection)   # server forces manual/confirmed (PV-05)
            dets = [x for x in dets if x.id != forced.id] + [forced]
            detail["detection"] = forced.model_dump()
        ctx.base = ctx.base.model_copy(update={"detections": dets})
        if d.rerun:
            fn = pipeline.run_battle
    elif action == "rerun_critic":
        fn = pipeline.recheck
    elif action == "edit_drop":
        assert plan is not None
        d = req.detail
        phases = [ph.model_copy(deep=True) for ph in plan.phases]
        phases[d.phase].drops[d.drop].at = d.at
        ctx.plan = plan.model_copy(update={"phases": phases})
        fn = pipeline.recheck
    elif action == "edit_grid":
        ctx.base = ctx.base.model_copy(update={"grid": req.detail.grid.model_copy(update={"source": "manual"})})
        detail["grid"]["source"] = "manual"
        fn = pipeline.recheck if ctx.plan is not None else pipeline.run_battle
    elif action == "budget_override":
        ctx.tracker.raise_caps()
        fn = pipeline.run_battle
    overrides.log_override(action, detail, run_id)
    events.emit(run_id, "override", "info", f"Override: {action}", {"detail": detail})
    if fn is not None:
        submit(ctx, fn)
    return OverrideResponse(run_id=run_id, state=ctx.state)


def run_advise(run_id: str) -> AdviceReport:
    """Strategies with the current army + alternative troop sets (D-17). One LLM call on the run's budget."""
    ctx = _get_run(run_id)
    if ctx.state == "running":
        raise ApiError(409, "The run is still in progress; wait for it to finish")
    if not ctx.base.detections:
        raise ApiError(409, "This run has no base map to advise on")
    _require_llm()
    events.emit(run_id, "advisor", "started", "Looking for other strategies and troop sets")
    try:
        report = advisor.run(run_id, ctx.base, ctx.army, ctx.plan, ctx.tracker)
    except BudgetExceeded as exc:
        events.emit(run_id, "advisor", "failed", f"Budget stop: {exc.reason}")
        raise ApiError(402, f"Advisor stopped by the budget: {exc.reason}. Use budget override to raise the cap.")
    except ConfigError as exc:
        raise ApiError(503, str(exc))
    except AgentError as exc:
        events.emit(run_id, "advisor", "failed", "Advisor output was invalid twice")
        raise ApiError(502, f"The advisor could not produce valid suggestions: {exc}")
    ctx.advice = report
    valid_s = sum(s.valid for s in report.strategies)
    valid_a = sum(a.valid for a in report.alternative_armies)
    events.emit(run_id, "advisor", "completed",
                f"{valid_s}/{len(report.strategies)} strategies and {valid_a}/{len(report.alternative_armies)} troop sets passed checks",
                {"advice": report.model_dump()})
    return report


def list_overrides(run_id: Optional[str] = None) -> list[OverrideRecord]:
    return overrides.list_overrides(run_id)


def log_override(req: Union[LockBuilderLog, ToggleRuleLog]) -> OkResponse:
    if req.action == "toggle_rule":
        stored = rules.load_rules()
        if not any(r.id == req.detail.rule_id for r in stored):
            raise ApiError(404, f"No stored rule '{req.detail.rule_id}'")
        rules.save_rules([r.model_copy(update={"enabled": req.detail.enabled}) if r.id == req.detail.rule_id else r for r in stored])
    overrides.log_override(req.action, req.detail.model_dump(), None)
    return OkResponse()


def get_rules() -> list[UserRule]:
    return rules.load_rules()


def put_rules(new_rules: list[UserRule]) -> list[UserRule]:
    try:
        return rules.save_rules(new_rules)
    except ValueError as exc:
        raise ApiError(422, str(exc))


VILLAGE_RULE_KINDS = {"hold_hero_for_war", "no_hero_upgrade_during_cwl", "max_builders_on_category"}


def village_plan(v: VillageInput) -> VillageResponse:
    """Plan with the request's rules plus the enabled village rules saved on the Rules page (rules.json).
    A request rule with the same id wins, so the Village form can override a stored rule."""
    given = {r.id for r in v.rules}
    stored = [r for r in rules.load_rules() if r.kind in VILLAGE_RULE_KINDS and r.enabled and r.id not in given]
    if stored:
        v = v.model_copy(update={"rules": [*v.rules, *stored]})
    plan = plan_village(v)
    return VillageResponse(plan=plan, review=review_village(v, plan), cost=None)


def demo(name: str) -> dict:
    if not DEMO_NAME.match(name or ""):
        raise ApiError(400, "Invalid demo name")
    root = (config.BACKEND_DIR / "demo_cache").resolve()
    path = (root / f"{name}.json").resolve()
    if path.parent != root:
        raise ApiError(400, "Invalid demo name")
    if not path.is_file():
        raise ApiError(404, f"No cached demo named '{name}'")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise ApiError(500, "Cached demo is unreadable")
    data["cached"] = True
    return data
