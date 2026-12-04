"""LLM access behind one interface (spec 8.3).

anthropic provider: forced tool use, the output is the tool's `input` dict.
No text scraping. Truncation or a missing tool block is a failure.
"""
from __future__ import annotations

import base64
import json
import logging
from typing import Any, Callable, Optional, TypeVar

from pydantic import ValidationError

from . import config, mock_data
from .cost import CostTracker, estimate_input_tokens

log = logging.getLogger(__name__)
T = TypeVar("T")
KINDS = {"scout", "tactician", "critic", "explain", "advisor"}


class ConfigError(Exception):
    """LLM provider not configured (mapped to HTTP 503)."""


class LLMOutputError(Exception):
    """Provider returned unusable output (no tool block, truncated)."""


class AgentError(Exception):
    """Clean error after the bounded retry failed."""


_client = None


def _anthropic_client(s: config.Settings):
    """Created lazily so the app runs without the anthropic package in mock mode.
    Tests monkeypatch this function with a fake client."""
    global _client
    if _client is None:
        import anthropic  # noqa: WPS433 (lazy import by design)
        _client = anthropic.Anthropic(api_key=s.llm_api_key, timeout=s.llm_timeout_s)
    return _client


def _count_images(messages: Optional[list]) -> tuple[int, int]:
    """(n_images, text_chars) inside few-shot extra messages."""
    n, chars = 0, 0
    for m in messages or []:
        content = m.get("content")
        if isinstance(content, str):
            chars += len(content)
            continue
        for block in content or []:
            if block.get("type") == "image":
                n += 1
            elif block.get("type") == "text":
                chars += len(block.get("text", ""))
            else:
                chars += len(json.dumps(block.get("input", {})))
    return n, chars


def complete_json(kind: str, system: str, user: str, tracker: CostTracker, tool_schema: dict,
                  image_bytes: Optional[bytes] = None, media_type: str = "image/png",
                  mock_context: Optional[dict] = None, extra_messages: Optional[list] = None) -> dict:
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    s = config.settings()
    if s.config_error:
        raise ConfigError(s.config_error)
    extra_imgs, extra_chars = _count_images(extra_messages)
    n_images = extra_imgs + (1 if image_bytes else 0)
    text_chars = len(system) + len(user) + len(json.dumps(tool_schema)) + extra_chars
    tracker.preflight(estimate_input_tokens(text_chars, n_images), s.llm_max_tokens)

    if s.llm_provider == "mock":
        tracker.add(0, 0)
        return mock_data.get(kind, mock_context)

    client = _anthropic_client(s)
    content: list[dict] = []
    if image_bytes:
        content.append({"type": "image", "source": {"type": "base64", "media_type": media_type,
                                                    "data": base64.b64encode(image_bytes).decode()}})
    content.append({"type": "text", "text": user})
    messages = list(extra_messages or []) + [{"role": "user", "content": content}]
    tool_name = f"submit_{kind}"
    resp = client.messages.create(
        model=s.llm_model,
        max_tokens=s.llm_max_tokens,
        temperature=0.2,
        system=system,
        messages=messages,
        tools=[{"name": tool_name, "description": f"Submit the {kind} result.", "input_schema": tool_schema}],
        tool_choice={"type": "tool", "name": tool_name},
    )
    usage = getattr(resp, "usage", None)
    tracker.add(getattr(usage, "input_tokens", 0) or 0, getattr(usage, "output_tokens", 0) or 0)
    if getattr(resp, "stop_reason", None) == "max_tokens":
        raise LLMOutputError("Output truncated (max_tokens)")
    for block in getattr(resp, "content", []) or []:
        if getattr(block, "type", None) == "tool_use" and getattr(block, "name", tool_name) == tool_name:
            data = getattr(block, "input", None)
            if not isinstance(data, dict):
                raise LLMOutputError("Tool input was not an object")
            return data
    raise LLMOutputError("No tool_use block in the response")


def _error_summary(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        parts = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:8]]
        return "; ".join(parts)
    return str(exc)[:500]


def call_and_validate(kind: str, parse: Callable[[dict], T], **kwargs: Any) -> T:
    """complete_json + parse, with exactly one retry that includes the validation error."""
    user = kwargs.pop("user")
    last: Exception = LLMOutputError("no attempt was made")
    for attempt in range(2):
        prompt = user if attempt == 0 else f"{user}\n\nYour previous output was invalid: {_error_summary(last)}"
        try:
            data = complete_json(kind, user=prompt, **kwargs)
            return parse(data)
        except (LLMOutputError, ValidationError, ValueError) as exc:
            # ValidationError is a ValueError subclass; bare ValueErrors raised by parse also retry.
            last = exc
            log.info("%s output invalid (attempt %d): %s", kind, attempt + 1, _error_summary(exc))
    raise AgentError(f"{kind} produced invalid output twice: {_error_summary(last)}")
