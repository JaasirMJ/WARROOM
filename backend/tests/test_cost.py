import pytest

from app import llm
from app.cost import BudgetExceeded, CostTracker, estimate_input_tokens


def test_co01_totals_and_usd(monkeypatch):
    monkeypatch.setenv("COST_PER_MTOK_IN", "3")
    monkeypatch.setenv("COST_PER_MTOK_OUT", "15")
    t = CostTracker()
    t.add(1_000_000, 100_000)
    s = t.summary()
    assert (s.calls, s.input_tokens, s.output_tokens) == (1, 1_000_000, 100_000)
    assert s.usd == pytest.approx(3 + 1.5)


def test_co03_preflight_blocks_worst_case(monkeypatch):
    monkeypatch.setenv("COST_PER_MTOK_IN", "3")
    monkeypatch.setenv("COST_PER_MTOK_OUT", "15")
    monkeypatch.setenv("MAX_RUN_BUDGET_USD", "0.01")
    t = CostTracker()
    # worst case: 2000 output tokens * 15/1e6 = 0.03 > 0.01 -> never sent
    sent = []
    monkeypatch.setattr(llm, "mock_data", type("M", (), {"get": staticmethod(lambda k, c: sent.append(k) or {})}))
    with pytest.raises(BudgetExceeded):
        llm.complete_json("critic", "s", "u", t, {})
    assert sent == [] and t.calls == 0 and t.summary().exceeded


def test_co03b_actual_exceeds_estimate_then_next_blocks(monkeypatch):
    monkeypatch.setenv("COST_PER_MTOK_IN", "1")
    monkeypatch.setenv("COST_PER_MTOK_OUT", "0")
    monkeypatch.setenv("MAX_RUN_BUDGET_USD", "0.001")
    t = CostTracker()
    t.preflight(100, 0)          # fits
    t.add(5000, 0)               # actual usage much larger
    assert t.summary().exceeded
    with pytest.raises(BudgetExceeded):
        t.preflight(1, 0)


def test_co07_zero_prices_call_cap(monkeypatch):
    monkeypatch.setenv("MAX_LLM_CALLS_PER_RUN", "2")
    t = CostTracker()
    for _ in range(2):
        llm.complete_json("critic", "s", "u", t, {})
    with pytest.raises(BudgetExceeded):
        llm.complete_json("critic", "s", "u", t, {})
    assert t.summary().usd == 0 and t.calls == 2


def test_estimate_conservative(monkeypatch):
    monkeypatch.setenv("EST_IMAGE_TOKENS", "1600")
    assert estimate_input_tokens(10, 1) == 4 + 1600


def test_raise_caps_keeps_spend(monkeypatch):
    monkeypatch.setenv("MAX_LLM_CALLS_PER_RUN", "3")
    t = CostTracker()
    t.add(10, 10)
    t.raise_caps()
    assert t.max_calls == 6 and t.budget_usd == 1.0 and t.calls == 1


def test_from_summary_includes_scout():
    t = CostTracker()
    t.add(5, 5)
    t2 = CostTracker.from_summary(t.summary())
    assert t2.calls == 1 and t2.summary().includes_scout
