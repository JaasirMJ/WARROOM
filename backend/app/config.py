"""Environment parsing and startup validation (spec Sections 4 and 8.1).

Settings are read from the environment on every call to `settings()` so tests can
change env vars with monkeypatch. The repo-root `.env` is loaded once at import
(existing env vars win).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional, cast

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
load_dotenv(REPO_ROOT / ".env", override=False)

PROVIDERS = {"mock", "anthropic"}
SCOUT_MODES = {"llm", "yolo", "hybrid"}
MISSING_KEY_ERROR = "LLM_PROVIDER=anthropic requires LLM_API_KEY and LLM_MODEL"


class StartupConfigError(RuntimeError):
    """Raised for configuration that must stop the app (e.g. unknown provider)."""


def _strip(v: Optional[str]) -> str:
    # tolerate inline comments copied from .env.example ("mock   # mock | anthropic")
    if v is None:
        return ""
    return v.split(" #")[0].strip()


def _int(name: str, default: int) -> int:
    raw = _strip(os.environ.get(name))
    return int(raw) if raw else default


def _float(name: str, default: float) -> float:
    raw = _strip(os.environ.get(name))
    return float(raw) if raw else default


def _bool(name: str, default: bool) -> bool:
    raw = _strip(os.environ.get(name)).lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _path(name: str, default: str) -> Path:
    raw = _strip(os.environ.get(name)) or default
    p = Path(raw)
    return p if p.is_absolute() else (REPO_ROOT / p)


@dataclass(frozen=True)
class Settings:
    llm_provider: Literal["mock", "anthropic"]
    llm_api_key: str
    llm_model: str
    llm_max_tokens: int
    llm_timeout_s: float
    use_cache_fallback: bool
    data_dir: Path
    frontend_origin: str
    frontend_dist: Path          # built website served by the API when it exists (D-46)
    max_upload_mb: int
    max_image_pixels: int
    max_stored_scans: int
    max_concurrent_runs: int
    cost_per_mtok_in: float
    cost_per_mtok_out: float
    max_run_budget_usd: float
    max_llm_calls_per_run: int
    est_image_tokens: int
    scout_mode: Literal["llm", "yolo", "hybrid"]
    scout_fewshot: bool
    yolo_weights_path: Path
    yolo_min_conf: float
    blur_min: float
    game_data_dir: Path
    max_video_mb: int
    max_video_seconds: int
    video_sample_every_s: float
    video_max_frames: int
    video_decode_timeout_s: float
    max_log_entries: int
    max_events_per_run: int

    @property
    def llm_configured(self) -> bool:
        return self.config_error is None

    @property
    def config_error(self) -> Optional[str]:
        if self.llm_provider == "anthropic" and (not self.llm_api_key or not self.llm_model):
            return MISSING_KEY_ERROR
        return None

    def __repr__(self) -> str:  # never leak the key in logs
        return f"Settings(provider={self.llm_provider!r}, model={self.llm_model!r}, key=<redacted>)"


def settings() -> Settings:
    provider = _strip(os.environ.get("LLM_PROVIDER")) or "mock"
    if provider not in PROVIDERS:
        raise StartupConfigError(f"LLM_PROVIDER must be one of {sorted(PROVIDERS)}, got {provider!r}")
    scout_mode = _strip(os.environ.get("SCOUT_MODE")) or "llm"
    if scout_mode not in SCOUT_MODES:
        raise StartupConfigError(f"SCOUT_MODE must be one of {sorted(SCOUT_MODES)}, got {scout_mode!r}")
    return Settings(
        llm_provider=cast(Literal["mock", "anthropic"], provider),
        llm_api_key=_strip(os.environ.get("LLM_API_KEY")),
        llm_model=_strip(os.environ.get("LLM_MODEL")),
        llm_max_tokens=_int("LLM_MAX_TOKENS", 2000),
        llm_timeout_s=_float("LLM_TIMEOUT_S", 60),
        use_cache_fallback=_bool("USE_CACHE_FALLBACK", True),
        data_dir=_path("DATA_DIR", "backend/data"),
        frontend_origin=_strip(os.environ.get("FRONTEND_ORIGIN")) or "http://localhost:5173",
        frontend_dist=_path("FRONTEND_DIST", "frontend/dist"),
        max_upload_mb=_int("MAX_UPLOAD_MB", 10),
        max_image_pixels=_int("MAX_IMAGE_PIXELS", 40_000_000),
        max_stored_scans=_int("MAX_STORED_SCANS", 50),
        max_concurrent_runs=_int("MAX_CONCURRENT_RUNS", 2),
        cost_per_mtok_in=_float("COST_PER_MTOK_IN", 0.0),
        cost_per_mtok_out=_float("COST_PER_MTOK_OUT", 0.0),
        max_run_budget_usd=_float("MAX_RUN_BUDGET_USD", 0.50),
        max_llm_calls_per_run=_int("MAX_LLM_CALLS_PER_RUN", 10),
        est_image_tokens=_int("EST_IMAGE_TOKENS", 1600),
        scout_mode=cast(Literal["llm", "yolo", "hybrid"], scout_mode),
        scout_fewshot=_bool("SCOUT_FEWSHOT", False),
        yolo_weights_path=_path("YOLO_WEIGHTS_PATH", "backend/models/scout.pt"),
        yolo_min_conf=_float("YOLO_MIN_CONF", 0.25),
        blur_min=_float("BLUR_MIN", 0.0),
        # Not in the spec's .env list: lets tests point game data at fixtures (DECISIONS D-03).
        game_data_dir=_path("GAME_DATA_DIR", "backend/game_data"),
        # Video scout (added after spec v2; DECISIONS D-16)
        max_video_mb=_int("MAX_VIDEO_MB", 100),
        max_video_seconds=_int("MAX_VIDEO_SECONDS", 180),
        video_sample_every_s=_float("VIDEO_SAMPLE_EVERY_S", 1.0),
        video_max_frames=_int("VIDEO_MAX_FRAMES", 60),
        video_decode_timeout_s=_float("VIDEO_DECODE_TIMEOUT_S", 30.0),
        max_log_entries=_int("MAX_LOG_ENTRIES", 5000),
        max_events_per_run=_int("MAX_EVENTS_PER_RUN", 500),
    )
