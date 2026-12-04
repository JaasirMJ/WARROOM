"""Bounded run executor (spec 8.5): MAX_CONCURRENT_RUNS workers, 429 when full, clean shutdown."""
from __future__ import annotations

import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Callable, Optional

from . import config, events, state
from .errors import ApiError
from .llm import AgentError, ConfigError
from .schemas import FinalReport

log = logging.getLogger(__name__)
SHUTDOWN_MSG = "Server shut down during the run"
_exec_lock = threading.Lock()
_executor: Optional[ThreadPoolExecutor] = None
_active = 0
_futures: dict[str, Future] = {}
_shutting_down = False


def start_executor() -> None:
    global _executor, _shutting_down
    with _exec_lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(max_workers=max(1, config.settings().max_concurrent_runs),
                                           thread_name_prefix="warroom-run")
        _shutting_down = False


def shutdown_executor() -> None:
    global _executor, _shutting_down
    with _exec_lock:
        _shutting_down = True
        ex, _executor = _executor, None
    if ex is not None:
        ex.shutdown(wait=False, cancel_futures=True)
    for ctx in state.all_runs():
        if ctx.state == "running":
            ctx.state, ctx.error = "error", SHUTDOWN_MSG


def _run_wrapper(ctx: state.RunContext, fn: Callable[[state.RunContext], FinalReport]) -> None:
    global _active
    try:
        report = fn(ctx)
        if ctx.state == "running" and not _shutting_down:
            ctx.report, ctx.state, ctx.error = report, "done", None
    except ConfigError as exc:
        ctx.state, ctx.error = "error", str(exc)
    except AgentError as exc:
        ctx.state, ctx.error = "error", f"An agent could not produce valid output: {exc}"
    except Exception:   # never leak a stack trace to the client
        log.exception("Run %s failed", ctx.run_id)
        ctx.state, ctx.error = "error", "The run failed unexpectedly; see the server log"
    finally:
        if ctx.state == "error":
            events.emit(ctx.run_id, "reviewer", "failed", ctx.error or "Run failed")
        with _exec_lock:
            _active -= 1


def submit(ctx: state.RunContext, fn: Callable[[state.RunContext], FinalReport]) -> None:
    global _active
    start_executor()
    with _exec_lock:
        if _active >= max(1, config.settings().max_concurrent_runs):
            raise ApiError(429, "Too many runs in progress; try again shortly")
        _active += 1
        ctx.state, ctx.error = "running", None
        state.put_run(ctx)
        executor = _executor
        assert executor is not None  # created by start_executor() above
        _futures[ctx.run_id] = executor.submit(_run_wrapper, ctx, fn)


def wait(run_id: str, timeout: float = 10.0) -> None:
    """Test/script helper: block until the run's current job finishes."""
    fut = _futures.get(run_id)
    if fut is not None:
        fut.result(timeout=timeout)


def reset() -> None:
    """Test helper: drop the executor and counters; the next submit() recreates it lazily."""
    global _active, _shutting_down
    shutdown_executor()
    with _exec_lock:
        _active = 0
        _futures.clear()
        _shutting_down = False
