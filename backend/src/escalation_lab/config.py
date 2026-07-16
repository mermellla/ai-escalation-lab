from __future__ import annotations

import os
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

T = TypeVar("T")

SUPPORTED_MODEL = "gpt-5.4-mini-2026-03-17"
PROMPT_ID = "support-investigation"
PROMPT_VERSION = "1"


def _boolean(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class LiveModelSettings:
    enabled: bool = False
    api_key: str | None = field(default=None, repr=False)
    model: str = SUPPORTED_MODEL
    max_input_chars: int = 32_768
    max_output_tokens: int = 2_000
    timeout_seconds: float = 30
    max_concurrency: int = 1
    max_runs_per_hour: int = 20
    max_estimated_cost_usd: float = 0.05

    def __post_init__(self) -> None:
        numeric_values = {
            "max_input_chars": self.max_input_chars,
            "max_output_tokens": self.max_output_tokens,
            "timeout_seconds": self.timeout_seconds,
            "max_concurrency": self.max_concurrency,
            "max_runs_per_hour": self.max_runs_per_hour,
            "max_estimated_cost_usd": self.max_estimated_cost_usd,
        }
        invalid = [name for name, value in numeric_values.items() if value <= 0]
        if invalid:
            raise ValueError(f"Live model limits must be positive: {', '.join(invalid)}")

    @classmethod
    def from_env(cls) -> "LiveModelSettings":
        model = os.getenv("ESCALATION_LAB_MODEL", SUPPORTED_MODEL)
        if model != SUPPORTED_MODEL:
            raise ValueError(f"Unsupported ESCALATION_LAB_MODEL: {model}")
        return cls(
            enabled=_boolean("ENABLE_LIVE_MODEL"),
            api_key=os.getenv("OPENAI_API_KEY") or None,
            model=model,
            max_input_chars=int(os.getenv("MODEL_MAX_INPUT_CHARS", "32768")),
            max_output_tokens=int(os.getenv("MODEL_MAX_OUTPUT_TOKENS", "2000")),
            timeout_seconds=float(os.getenv("MODEL_TIMEOUT_SECONDS", "30")),
            max_concurrency=int(os.getenv("MODEL_MAX_CONCURRENCY", "1")),
            max_runs_per_hour=int(os.getenv("MODEL_MAX_RUNS_PER_HOUR", "20")),
            max_estimated_cost_usd=float(
                os.getenv("MODEL_MAX_ESTIMATED_COST_USD", "0.05")
            ),
        )

    @property
    def available(self) -> bool:
        return self.enabled and bool(self.api_key)

    def maximum_request_cost(self, input_chars: int) -> float:
        estimated_input_tokens = (input_chars + 3) // 4
        return (
            estimated_input_tokens * 0.75
            + self.max_output_tokens * 4.50
        ) / 1_000_000


class LiveModelUnavailable(RuntimeError):
    pass


class LiveModelLimitExceeded(RuntimeError):
    pass


class LiveModelTimeout(RuntimeError):
    pass


class LiveModelProviderFailure(RuntimeError):
    pass


class LiveModelOutputFailure(RuntimeError):
    pass


class ModelExecutionGate:
    """Process-local protection for the explicitly private live-model path."""

    def __init__(
        self,
        settings: LiveModelSettings,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.settings = settings
        self.clock = clock
        self._semaphore = threading.BoundedSemaphore(settings.max_concurrency)
        self._lock = threading.Lock()
        self._runs: deque[float] = deque()

    def execute(self, input_chars: int, operation: Callable[[], T]) -> T:
        if not self.settings.available:
            raise LiveModelUnavailable("Live model execution is disabled in this deployment")
        if input_chars > self.settings.max_input_chars:
            raise LiveModelLimitExceeded("The model input exceeds the configured limit")
        if self.settings.maximum_request_cost(input_chars) > self.settings.max_estimated_cost_usd:
            raise LiveModelLimitExceeded("The request exceeds the configured cost ceiling")

        if not self._semaphore.acquire(blocking=False):
            raise LiveModelLimitExceeded("Another private model run is already active")
        try:
            now = self.clock()
            with self._lock:
                while self._runs and now - self._runs[0] >= 3600:
                    self._runs.popleft()
                if len(self._runs) >= self.settings.max_runs_per_hour:
                    raise LiveModelLimitExceeded(
                        "The private model run limit has been reached"
                    )
                self._runs.append(now)
            return operation()
        finally:
            self._semaphore.release()
