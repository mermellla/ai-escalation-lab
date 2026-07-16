import pytest

from escalation_lab.config import (
    LiveModelLimitExceeded,
    LiveModelSettings,
    LiveModelUnavailable,
    ModelExecutionGate,
)
from escalation_lab.store import InvestigationStore
from escalation_lab.api import corpus, engine


def test_model_gate_requires_both_flag_and_server_key() -> None:
    gate = ModelExecutionGate(LiveModelSettings(enabled=True, api_key=None))

    with pytest.raises(LiveModelUnavailable):
        gate.execute(10, lambda: "unreachable")


def test_model_gate_enforces_hourly_and_cost_limits() -> None:
    now = [100.0]
    settings = LiveModelSettings(
        enabled=True,
        api_key="test-key",
        max_runs_per_hour=1,
        max_estimated_cost_usd=0.05,
    )
    gate = ModelExecutionGate(settings, clock=lambda: now[0])

    assert gate.execute(100, lambda: "ok") == "ok"
    with pytest.raises(LiveModelLimitExceeded, match="run limit"):
        gate.execute(100, lambda: "blocked")

    now[0] += 3600
    assert gate.execute(100, lambda: "recovered") == "recovered"

    strict_cost = ModelExecutionGate(
        LiveModelSettings(
            enabled=True,
            api_key="test-key",
            max_estimated_cost_usd=0.000001,
        )
    )
    with pytest.raises(LiveModelLimitExceeded, match="cost ceiling"):
        strict_cost.execute(100, lambda: "blocked")


def test_model_gate_enforces_input_and_concurrency_limits() -> None:
    settings = LiveModelSettings(
        enabled=True,
        api_key="test-key",
        max_input_chars=100,
        max_concurrency=1,
    )
    gate = ModelExecutionGate(settings)

    with pytest.raises(LiveModelLimitExceeded, match="input"):
        gate.execute(101, lambda: "blocked")

    def nested_request() -> str:
        return gate.execute(10, lambda: "unreachable")

    with pytest.raises(LiveModelLimitExceeded, match="already active"):
        gate.execute(10, nested_request)

    assert gate.execute(10, lambda: "recovered") == "recovered"


def test_investigation_store_is_bounded_and_expires_entries() -> None:
    now = [10.0]
    store = InvestigationStore(max_items=1, ttl_seconds=5, clock=lambda: now[0])
    first = engine.investigate(corpus.get("case-001"))
    second = engine.investigate(corpus.get("case-002"))

    store.put(first)
    store.put(second)
    with pytest.raises(KeyError):
        store.get(first.investigation_id)
    assert store.get(second.investigation_id) == second

    now[0] += 6
    with pytest.raises(KeyError):
        store.get(second.investigation_id)
