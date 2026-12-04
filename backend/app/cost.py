"""Per-run cost tracking with worst-case pre-flight (spec 8.2).

Semantics (DECISIONS D-05): a call starts only if its worst-case cost (estimated
input + LLM_MAX_TOKENS output) fits within the remaining budget and the call cap
is not reached. A started call is never cancelled. Actual spend can exceed the
budget only if the input estimate was too low; then `exceeded=True` and the next
pre-flight blocks.
"""
from __future__ import annotations

import math
import threading
from typing import Optional

from . import config
from .schemas import CostSummary


class BudgetExceeded(Exception):
    def __init__(self, summary: CostSummary, reason: str):
        super().__init__(reason)
        self.summary = summary
        self.reason = reason


def estimate_input_tokens(text_chars: int, n_images: int) -> int:
    return math.ceil(text_chars / 3) + n_images * config.settings().est_image_tokens


class CostTracker:
    def __init__(self, budget_usd: Optional[float] = None, max_calls: Optional[int] = None):
        s = config.settings()
        self.budget_usd = s.max_run_budget_usd if budget_usd is None else budget_usd
        self.max_calls = s.max_llm_calls_per_run if max_calls is None else max_calls
        self.p_in = s.cost_per_mtok_in
        self.p_out = s.cost_per_mtok_out
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.usd_spent = 0.0
        self.includes_scout = False
        self.blocked = False
        self._lock = threading.Lock()

    def usd(self, tokens_in: int, tokens_out: int) -> float:
        return tokens_in / 1e6 * self.p_in + tokens_out / 1e6 * self.p_out

    def preflight(self, est_in: int, est_out: int) -> None:
        with self._lock:
            if self.calls >= self.max_calls:
                self.blocked = True
                raise BudgetExceeded(self._summary(), f"LLM call cap reached ({self.calls}/{self.max_calls})")
            worst = self.usd_spent + self.usd(est_in, est_out)
            if worst > self.budget_usd:
                self.blocked = True
                raise BudgetExceeded(
                    self._summary(),
                    f"Next call could cost up to ${worst - self.usd_spent:.4f}; "
                    f"spent ${self.usd_spent:.4f} of ${self.budget_usd:.2f}",
                )

    def add(self, tokens_in: int, tokens_out: int) -> None:
        with self._lock:
            self.calls += 1
            self.input_tokens += int(tokens_in)
            self.output_tokens += int(tokens_out)
            self.usd_spent += self.usd(tokens_in, tokens_out)

    def raise_caps(self) -> None:
        """Budget override: double budget and call cap; spend so far is kept."""
        with self._lock:
            self.budget_usd *= 2
            self.max_calls *= 2
            self.blocked = False

    def _summary(self) -> CostSummary:
        return CostSummary(
            calls=self.calls,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            usd=round(self.usd_spent, 6),
            budget_usd=self.budget_usd,
            exceeded=self.blocked or self.usd_spent > self.budget_usd,
            includes_scout=self.includes_scout,
        )

    def summary(self) -> CostSummary:
        with self._lock:
            return self._summary()

    @classmethod
    def from_summary(cls, summary: CostSummary) -> "CostTracker":
        t = cls()
        t.calls = summary.calls
        t.input_tokens = summary.input_tokens
        t.output_tokens = summary.output_tokens
        t.usd_spent = summary.usd
        t.includes_scout = True
        return t
