"""FastAPI adapter (spec 8.1, Section 9). Business logic lives in service.py."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Annotated, Any, Optional

from fastapi import Body, FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import config, demo_kit, service, service_rules, spa
from .images import CHUNK
from .schemas import (AdviceReport, AgentEvent, BaseMap, AttackPlan, LayoutCheckRequest, LayoutCheckResponse,
                      LiveCallResponse, LiveStateRequest, LootRequest, LootResponse, OutcomeRequest, HistoryItem, ScanLogItem,
                      WarScoreRequest, WarScoreResponse, LayoutSlot, WarState, AnalyzeRequest, AnalyzeResponse, CostSummary, HealthResponse,
                      OkResponse, OverrideLogRequest, OverrideRecord, OverrideResponse,
                      RunOverrideRequest, RunStatusResponse, ScoutResponse, UserRule, VideoScoutResponse,
                      VillageInput, VillageResponse)

log = logging.getLogger("warroom")
SETTINGS = config.settings()   # raises StartupConfigError on an unknown provider (startup validation)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    service.start_executor()
    if SETTINGS.config_error:
        log.warning("LLM not configured: %s", SETTINGS.config_error)   # never logs the key
    yield
    service.shutdown_executor()


app = FastAPI(title="WARROOM", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[SETTINGS.frontend_origin], allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])
if spa.dist_ready(SETTINGS.frontend_dist):
    # one-URL deployment: the built website is served by this server too (D-46)
    app.add_middleware(spa.SpaMiddleware, dist=SETTINGS.frontend_dist)


# ---------------------------------------------------------------- error handling (R19)
def _err(status: int, message: str, details: Optional[list] = None) -> JSONResponse:
    body: dict[str, Any] = {"error": message}
    if details is not None:
        body["details"] = details
    return JSONResponse(status_code=status, content=body)


@app.exception_handler(service.ApiError)
async def api_error_handler(_req: Request, exc: service.ApiError):
    return _err(exc.status, exc.message, exc.details)


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(_req: Request, exc: StarletteHTTPException):
    return _err(exc.status_code, str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_req: Request, exc: RequestValidationError):
    details = [{k: v for k, v in e.items() if k not in ("input", "ctx", "url")} for e in exc.errors()]
    return _err(422, "Invalid request", details)


@app.exception_handler(Exception)
async def unexpected_error_handler(_req: Request, exc: Exception):
    log.exception("Unhandled error", exc_info=exc)
    return _err(500, "Internal error")


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; img-src 'self'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "cross-origin",
}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        response.headers.setdefault(k, v)
    return response


@app.middleware("http")
async def upload_size_guard(request: Request, call_next):
    """Reject oversized uploads from Content-Length before the body is parsed (8.1 step 1)."""
    limits = {"/battle/scout": config.settings().max_upload_mb, "/battle/scout-video": config.settings().max_video_mb}
    if request.method == "POST" and request.url.path in limits:
        mb = limits[request.url.path]
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > mb * 1024 * 1024 + 64 * 1024:   # allowance for multipart framing
            return _err(413, f"File too large (max {mb} MB)")
    return await call_next(request)


# ---------------------------------------------------------------- routes
@app.get("/health", response_model=HealthResponse)
def health():
    return service.health()


@app.post("/battle/scout", response_model=ScoutResponse)
def battle_scout(file: UploadFile = File(...)):
    def chunks():
        while True:
            block = file.file.read(CHUNK)
            if not block:
                break
            yield block
    return service.battle_scout(chunks())


@app.post("/battle/scout-video", response_model=VideoScoutResponse)
def battle_scout_video(file: UploadFile = File(...)):
    def chunks():
        while True:
            block = file.file.read(CHUNK)
            if not block:
                break
            yield block
    return service.battle_scout_video(chunks())


@app.get("/scans/{scan_id}/image")
def scan_image(scan_id: str):
    return Response(content=service.scan_image(scan_id), media_type="image/png")


@app.post("/battle/analyze", response_model=AnalyzeResponse)
def battle_analyze(req: AnalyzeRequest):
    return service.battle_analyze(req)


@app.get("/runs/{run_id}", response_model=RunStatusResponse)
def run_status(run_id: str):
    return service.run_status(run_id)


@app.get("/runs/{run_id}/events", response_model=list[AgentEvent])
def run_events(run_id: str):
    return service.run_events(run_id)


@app.get("/runs/{run_id}/cost", response_model=CostSummary)
def run_cost(run_id: str):
    return service.run_cost(run_id)


@app.post("/runs/{run_id}/override", response_model=OverrideResponse)
def run_override(run_id: str, req: Annotated[RunOverrideRequest, Body()]):
    return service.run_override(run_id, req)


@app.post("/runs/{run_id}/advise", response_model=AdviceReport)
def run_advise(run_id: str):
    return service.run_advise(run_id)


@app.get("/overrides", response_model=list[OverrideRecord])
def list_overrides(run_id: Optional[str] = None):
    return service.list_overrides(run_id)


@app.post("/overrides/log", response_model=OkResponse)
def log_override(req: Annotated[OverrideLogRequest, Body()]):
    return service.log_override(req)


@app.get("/profile/rules", response_model=list[UserRule])
def get_rules():
    return service.get_rules()


@app.put("/profile/rules", response_model=list[UserRule])
def put_rules(new_rules: list[UserRule]):
    return service.put_rules(new_rules)


@app.post("/village/plan", response_model=VillageResponse)
def village_plan(v: VillageInput):
    return service.village_plan(v)


@app.get("/demo-kit")
def demo_kit_route():
    return demo_kit.kit()


@app.get("/demo-kit/base.png")
def demo_kit_base():
    return Response(content=demo_kit.base_png(), media_type="image/png", headers={"Cache-Control": "no-store"})


@app.get("/demo/{name:path}")
def demo(name: str):
    return service.demo(name)


# ---------------------------------------------------------------- WARROOM_RULES additions
from pydantic import BaseModel as _BM  # noqa: E402


class GridOverlayRequest(_BM):
    base_map: BaseMap
    plan: Optional[AttackPlan] = None


class LayoutBaseRequest(_BM):
    base_map: BaseMap
    town_hall: Optional[int] = None
    slot: LayoutSlot = "home"
    war_state: WarState = "none"
    farming: bool = False


@app.post("/runs/{run_id}/live-call", response_model=LiveCallResponse)
def run_live_call(run_id: str, st: LiveStateRequest):
    return service_rules.run_live_call(run_id, st)


@app.post("/runs/{run_id}/outcome", response_model=OkResponse)
def run_outcome(run_id: str, req: OutcomeRequest):
    return service_rules.run_outcome(run_id, req)


@app.get("/scans", response_model=list[ScanLogItem])
def scans(limit: int = 50):
    return service.scan_history(max(1, min(limit, 200)))


@app.get("/history", response_model=list[HistoryItem])
def history():
    return service_rules.history()


@app.get("/memory/similar")
def memory_similar(run_id: str):
    return service_rules.similar_runs(run_id)


@app.get("/rules/catalog")
def rules_catalog():
    return service_rules.rules_catalog_list()


@app.get("/game/constants")
def game_constants():
    return service_rules.game_constants()


@app.post("/grid/overlay")
def grid_overlay(req: GridOverlayRequest):
    return service_rules.grid_overlay(req.base_map, req.plan)


@app.post("/layout/check", response_model=LayoutCheckResponse)
def layout_check(req: LayoutCheckRequest):
    return service_rules.layout_check(req)


@app.post("/layout/check-base", response_model=LayoutCheckResponse)
def layout_check_base(req: LayoutBaseRequest):
    return service_rules.layout_check_base(req.base_map, req.town_hall, req.slot, req.war_state, req.farming)


@app.post("/loot/estimate", response_model=LootResponse)
def loot_estimate(req: LootRequest):
    return service_rules.loot_estimate(req)


@app.post("/war/score", response_model=WarScoreResponse)
def war_score(req: WarScoreRequest):
    return service_rules.war_score(req)


@app.get("/coc/{kind}/{tag}")
def coc(kind: str, tag: str):
    if kind not in ("player", "war", "cwl"):
        raise service.ApiError(404, "Unknown Clash of Clans API lookup")
    return service_rules.coc(kind, tag)
