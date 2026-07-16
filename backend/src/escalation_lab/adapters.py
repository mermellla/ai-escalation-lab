from __future__ import annotations

import asyncio
import hashlib
import json
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

from agents_support_ops import (
    CircuitOpenError,
    EscalationPackage,
    ExecutionMode,
    FailurePolicy,
    ModelOutputProvenance,
    ModelRunMetadata,
    Redactor,
    ReplayBundle,
    RunProvenance,
    TokenUsage,
    ToolExchange,
    ToolExecutor,
    ToolResultProvenance,
)
from pydantic import ValidationError

from .config import (
    PROMPT_ID,
    PROMPT_VERSION,
    LiveModelLimitExceeded,
    LiveModelOutputFailure,
    LiveModelProviderFailure,
    LiveModelSettings,
    LiveModelTimeout,
)
from .models import (
    Investigation,
    InvestigationDraft,
    InvestigationMetrics,
    RecordedInvestigationOutput,
    SupportCase,
    ToolRun,
)

PRICING_CATALOG_VERSION = "2026-07-16"
INPUT_USD_PER_MILLION = 0.75
CACHED_INPUT_USD_PER_MILLION = 0.075
OUTPUT_USD_PER_MILLION = 4.50


class InvestigationAdapter(Protocol):
    def investigate(
        self, case: SupportCase, *, simulate_failure: bool = False
    ) -> Investigation: ...


@dataclass(frozen=True)
class ModelRunnerResult:
    draft: InvestigationDraft
    usage: TokenUsage


class StructuredModelRunner(Protocol):
    def run(
        self,
        *,
        prompt: str,
        input_json: str,
        settings: LiveModelSettings,
        trace_id: str,
    ) -> ModelRunnerResult: ...


class AgentsSDKModelRunner:
    """Lazy OpenAI Agents SDK runner so disabled deployments import no provider client."""

    def run(
        self,
        *,
        prompt: str,
        input_json: str,
        settings: LiveModelSettings,
        trace_id: str,
    ) -> ModelRunnerResult:
        try:
            from agents import (  # type: ignore[import-not-found]
                Agent,
                AgentsException,
                ModelSettings,
                OpenAIProvider,
                RunConfig,
                Runner,
            )
            from openai import (
                APIConnectionError,
                APIStatusError,
                APITimeoutError,
                AsyncOpenAI,
                RateLimitError,
            )
            from openai.types.shared import Reasoning
        except ImportError:
            raise LiveModelProviderFailure(
                "Install the backend model extra to enable private model execution"
            ) from None

        agent = Agent(
            name="Support investigation analyst",
            instructions=prompt,
            model=settings.model,
            model_settings=ModelSettings(
                max_tokens=settings.max_output_tokens,
                reasoning=Reasoning(effort="low"),
                verbosity="low",
                store=False,
                tool_choice="none",
                parallel_tool_calls=False,
            ),
            output_type=InvestigationDraft,
            tools=[],
        )

        async def execute() -> Any:
            client = AsyncOpenAI(
                api_key=settings.api_key,
                timeout=settings.timeout_seconds,
                max_retries=0,
            )
            provider = OpenAIProvider(openai_client=client, use_responses=True)
            try:
                return await Runner.run(
                    agent,
                    input_json,
                    max_turns=1,
                    run_config=RunConfig(
                        model_provider=provider,
                        trace_id=trace_id,
                        trace_include_sensitive_data=False,
                        workflow_name="AI Escalation Lab private investigation",
                    ),
                )
            finally:
                await client.close()

        try:
            result = asyncio.run(execute())
        except RateLimitError:
            raise LiveModelLimitExceeded("The model provider rate limit was reached") from None
        except APITimeoutError:
            raise TimeoutError("The model provider timed out") from None
        except APIConnectionError:
            raise ConnectionError("The model provider connection failed") from None
        except APIStatusError:
            raise LiveModelProviderFailure("The model provider rejected the request") from None
        except (AgentsException, TypeError, ValidationError, ValueError):
            raise LiveModelOutputFailure("The model output did not match the schema") from None

        try:
            draft = result.final_output_as(InvestigationDraft, raise_if_incorrect_type=True)
        except TypeError:
            raise LiveModelOutputFailure("The model output did not match the schema") from None
        usage = result.context_wrapper.usage
        return ModelRunnerResult(
            draft=draft,
            usage=TokenUsage(
                request_count=usage.requests,
                input_tokens=usage.input_tokens,
                cached_input_tokens=getattr(usage.input_tokens_details, "cached_tokens", 0) or 0,
                output_tokens=usage.output_tokens,
                reasoning_output_tokens=(
                    getattr(usage.output_tokens_details, "reasoning_tokens", 0) or 0
                ),
                total_tokens=usage.total_tokens,
            ),
        )


class DeterministicInvestigationAdapter:
    """Credential-free evidence adapter used by public runs and CI evaluation."""

    @staticmethod
    def escalation_decision(
        case: SupportCase,
    ) -> Literal["escalate", "do_not_escalate"]:
        """Apply the public severity/evidence rule without reading fixture expectations."""

        has_observed_system_evidence = any(
            item.source not in {"customer_ticket", "runbook"} for item in case.evidence
        )
        if case.severity in {"medium", "high"} and has_observed_system_evidence:
            return "escalate"
        return "do_not_escalate"

    def investigate(
        self, case: SupportCase, *, simulate_failure: bool = False
    ) -> Investigation:
        started = time.perf_counter()
        trace_id = f"trace_{uuid.uuid4().hex}"
        investigation_id = f"inv_{uuid.uuid4().hex[:16]}"
        calls = 0

        def inspect_evidence() -> str:
            nonlocal calls
            calls += 1
            if simulate_failure and calls < 3:
                raise TimeoutError("Evidence service timed out")
            return f"Inspected {len(case.evidence)} allowed evidence items"

        executor: ToolExecutor[[], str] = ToolExecutor(
            FailurePolicy(
                max_attempts=3,
                base_delay_seconds=0,
                circuit_failure_threshold=3,
                circuit_cooldown_seconds=30,
            ),
            sleep=lambda _: None,
        )
        tool_started = time.perf_counter()
        detail = inspect_evidence() if not simulate_failure else executor.execute(inspect_evidence)
        tool_latency = (time.perf_counter() - tool_started) * 1000

        confirmed = [case.expected_claim]
        hypotheses = [case.expected_hypothesis]
        claim_evidence = {case.expected_claim: [case.evidence[1].evidence_id]}
        narrative_evidence = {
            "summary": [case.evidence[0].evidence_id],
            "impact": [case.evidence[1].evidence_id],
            "reproduction_steps": [
                case.evidence[0].evidence_id,
                case.evidence[1].evidence_id,
            ],
            "suspected_component": [case.evidence[1].evidence_id],
            "recommended_next_action": [
                case.evidence[1].evidence_id,
                case.evidence[2].evidence_id,
            ],
        }
        escalation_decision = self.escalation_decision(case)
        if escalation_decision == "escalate":
            impact = f"The {case.severity}-severity report is reproducible in the seeded case."
            recommended_next_action = (
                f"Review the {case.suspected_component} using the cited evidence, then decide "
                "whether to repair data or change the service behavior."
            )
        else:
            impact = (
                "The evidence describes a low-severity condition with a documented support "
                "resolution."
            )
            recommended_next_action = (
                f"Apply the documented {case.suspected_component} support procedure and close "
                "without engineering escalation unless new evidence changes the scope."
            )
        escalation = EscalationPackage(
            escalation_id=f"esc_{case.case_id}",
            ticket_id=case.case_id,
            summary=case.customer_report,
            impact=impact,
            evidence=case.evidence,
            reproduction_steps=case.expected_investigation_steps,
            suspected_component=case.suspected_component,
            recommended_next_action=recommended_next_action,
            confirmed_claims=confirmed,
            hypotheses=hypotheses,
            claim_evidence=claim_evidence,
            narrative_evidence=narrative_evidence,
            trace_id=trace_id,
        )
        exchange = ToolExchange(
            tool_call_id=f"tool_{uuid.uuid4().hex[:12]}",
            tool_name="inspect_case_evidence",
            arguments={"case_id": case.case_id},
            result=detail,
            attempt=calls,
            latency_ms=tool_latency,
            result_provenance=ToolResultProvenance.EXECUTED,
        )
        provenance = RunProvenance(
            execution_mode=ExecutionMode.DETERMINISTIC,
            tool_results=ToolResultProvenance.EXECUTED,
            model_output=ModelOutputProvenance.NOT_USED,
        )
        tool_runs = [
            ToolRun(
                tool_name="inspect_case_evidence",
                status="retried" if executor.retry_count else "succeeded",
                attempts=calls,
                latency_ms=tool_latency,
                detail=detail,
            )
        ]
        latency = (time.perf_counter() - started) * 1000
        metrics = InvestigationMetrics(
            latency_ms=latency,
            retries=executor.retry_count,
            token_usage=TokenUsage(),
            estimated_cost_usd=0,
            circuit_status=executor.circuit_status,
        )
        recorded_output = RecordedInvestigationOutput(
            evidence=case.evidence,
            investigation_steps=case.expected_investigation_steps,
            confirmed_claims=confirmed,
            hypotheses=hypotheses,
            tool_runs=tool_runs,
            metrics=metrics,
            escalation_decision=escalation_decision,
            escalation=escalation,
        )
        replay = ReplayBundle(
            replay_id=f"replay_{investigation_id}",
            trace_id=trace_id,
            ticket={
                "case_id": case.case_id,
                "customer_report": case.customer_report,
                "category": case.category,
            },
            evidence=case.evidence,
            tool_exchanges=[exchange],
            token_usage={"input": 0, "output": 0, "total": 0},
            estimated_cost_usd=0,
            generated_model_output=False,
            provenance=provenance,
            recorded_output=recorded_output.model_dump(mode="json"),
        ).with_integrity()
        return Investigation(
            investigation_id=investigation_id,
            case_id=case.case_id,
            trace_id=trace_id,
            status="awaiting_approval",
            evidence=case.evidence,
            investigation_steps=case.expected_investigation_steps,
            confirmed_claims=confirmed,
            hypotheses=hypotheses,
            tool_runs=tool_runs,
            metrics=metrics,
            escalation_decision=escalation_decision,
            escalation=escalation,
            replay=replay,
            provenance=provenance,
        )

    def replay(self, original: Investigation) -> Investigation:
        source = original.replay
        if not source.verify_integrity():
            raise ValueError("Replay bundle integrity verification failed")
        if source.recorded_output is None:
            raise ValueError("Replay bundle does not contain sealed recorded output")
        try:
            recorded = RecordedInvestigationOutput.model_validate(source.recorded_output)
            case_id = str(source.ticket["case_id"])
        except (KeyError, TypeError, ValidationError):
            raise ValueError("Replay bundle recorded output is invalid") from None

        investigation_id = f"inv_{uuid.uuid4().hex[:16]}"
        provenance = source.provenance.model_copy(deep=True)
        provenance.tool_results = ToolResultProvenance.RECORDED
        provenance.parent_replay_id = source.replay_id
        if source.model_run is not None:
            provenance.model_output = ModelOutputProvenance.RECORDED

        exchanges = [
            exchange.model_copy(
                update={"result_provenance": ToolResultProvenance.RECORDED}
            )
            for exchange in source.tool_exchanges
        ]
        bundle = source.model_copy(
            update={
                "replay_id": f"replay_{investigation_id}",
                "provenance": provenance,
                "tool_exchanges": exchanges,
                "integrity": None,
            },
            deep=True,
        ).with_integrity()
        approval = bundle.approvals[-1] if bundle.approvals else None
        status = approval.decision if approval else "awaiting_approval"
        return Investigation(
            investigation_id=investigation_id,
            case_id=case_id,
            trace_id=bundle.trace_id,
            status=status,
            evidence=recorded.evidence,
            investigation_steps=recorded.investigation_steps,
            confirmed_claims=recorded.confirmed_claims,
            hypotheses=recorded.hypotheses,
            tool_runs=recorded.tool_runs,
            metrics=recorded.metrics,
            escalation_decision=recorded.escalation_decision,
            escalation=recorded.escalation,
            replay=bundle,
            provenance=provenance,
            model_run=bundle.model_run,
            approval=approval,
        )

    def baseline(self, case: SupportCase) -> Investigation:
        investigation = self.investigate(case)
        investigation.investigation_steps = case.expected_investigation_steps[:1]
        investigation.confirmed_claims = []
        investigation.hypotheses = ["The report may require engineering review."]
        investigation.escalation.confirmed_claims = []
        investigation.escalation.claim_evidence = {}
        investigation.escalation.hypotheses = investigation.hypotheses
        baseline_evidence_id = investigation.evidence[0].evidence_id
        investigation.escalation.narrative_evidence = {
            field: [baseline_evidence_id]
            for field in (
                "summary",
                "impact",
                "reproduction_steps",
                "suspected_component",
                "recommended_next_action",
            )
        }
        # The baseline represents a simple always-escalate policy. It is intentionally
        # independent from the fixture's expected decision.
        investigation.escalation_decision = "escalate"
        investigation.replay = self._seal_recorded_output(investigation)
        return investigation

    @staticmethod
    def _seal_recorded_output(investigation: Investigation) -> ReplayBundle:
        recorded = RecordedInvestigationOutput(
            evidence=investigation.evidence,
            investigation_steps=investigation.investigation_steps,
            confirmed_claims=investigation.confirmed_claims,
            hypotheses=investigation.hypotheses,
            tool_runs=investigation.tool_runs,
            metrics=investigation.metrics,
            escalation_decision=investigation.escalation_decision,
            escalation=investigation.escalation,
        )
        return investigation.replay.model_copy(
            update={
                "recorded_output": recorded.model_dump(mode="json"),
                "integrity": None,
            },
            deep=True,
        ).with_integrity()


class OpenAIInvestigationAdapter:
    """Private structured-output adapter over a redacted recorded evidence snapshot."""

    def __init__(
        self,
        settings: LiveModelSettings,
        *,
        deterministic: DeterministicInvestigationAdapter | None = None,
        runner: StructuredModelRunner | None = None,
        redactor: Redactor | None = None,
    ) -> None:
        self.settings = settings
        self.deterministic = deterministic or DeterministicInvestigationAdapter()
        self.runner = runner or AgentsSDKModelRunner()
        self.redactor = redactor or Redactor()
        self.executor: ToolExecutor[[], ModelRunnerResult] = ToolExecutor(
            FailurePolicy(
                max_attempts=2,
                base_delay_seconds=0.1,
                max_delay_seconds=0.1,
                circuit_failure_threshold=3,
                circuit_cooldown_seconds=60,
            )
        )
        self.prompt = self._load_prompt()
        self.prompt_sha256 = hashlib.sha256(self.prompt.encode("utf-8")).hexdigest()

    @staticmethod
    def _load_prompt() -> str:
        path = Path(__file__).with_name("prompts") / "support-investigation-v1.md"
        return path.read_text(encoding="utf-8")

    def input_json(self, case: SupportCase, bundle: ReplayBundle) -> str:
        payload = self.redactor.redact(
            {
                "ticket": {
                    "case_id": case.case_id,
                    "category": case.category,
                    "severity": case.severity,
                    "customer_report": case.customer_report,
                },
                "allowed_evidence": [item.model_dump(mode="json") for item in bundle.evidence],
                "recorded_tool_results": [
                    exchange.model_dump(mode="json") for exchange in bundle.tool_exchanges
                ],
            }
        )
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def _redacted_case(self, case: SupportCase) -> SupportCase:
        return SupportCase.model_validate(
            self.redactor.redact(case.model_dump(mode="json"))
        )

    def _redacted_draft(self, draft: InvestigationDraft) -> InvestigationDraft:
        try:
            return InvestigationDraft.model_validate(
                self.redactor.redact(draft.model_dump(mode="json"))
            )
        except ValidationError:
            raise LiveModelOutputFailure(
                "The model output did not match the redacted schema"
            ) from None

    def _redacted_investigation(self, investigation: Investigation) -> Investigation:
        payload = self.redactor.redact(investigation.model_dump(mode="json"))
        replay_payload = payload.get("replay")
        if not isinstance(replay_payload, dict):
            raise LiveModelOutputFailure("The redacted replay payload is invalid")
        replay_payload["integrity"] = None
        try:
            safe = Investigation.model_validate(payload)
        except ValidationError:
            raise LiveModelOutputFailure(
                "The redacted investigation did not match the storage schema"
            ) from None
        safe.replay = safe.replay.with_integrity()
        return safe

    def investigate(
        self, case: SupportCase, *, simulate_failure: bool = False
    ) -> Investigation:
        safe_case = self._redacted_case(case)
        base = self.deterministic.investigate(
            safe_case, simulate_failure=simulate_failure
        )
        return self._generate(
            safe_case, base, ModelOutputProvenance.NEWLY_GENERATED
        )

    def regenerate(self, case: SupportCase, original: Investigation) -> Investigation:
        if not original.replay.verify_integrity():
            raise ValueError("Replay bundle integrity verification failed")
        safe_case = self._redacted_case(case)
        base = self.deterministic.replay(original)
        base.trace_id = f"trace_{uuid.uuid4().hex}"
        base.status = "awaiting_approval"
        base.approval = None
        base.started_at = datetime.now(UTC)
        base.replay = base.replay.model_copy(
            update={"approvals": [], "integrity": None}, deep=True
        )
        return self._generate(
            safe_case,
            base,
            ModelOutputProvenance.REGENERATED,
            parent_replay_id=original.replay.replay_id,
        )

    def _generate(
        self,
        case: SupportCase,
        investigation: Investigation,
        output_provenance: ModelOutputProvenance,
        *,
        parent_replay_id: str | None = None,
    ) -> Investigation:
        input_json = self.input_json(case, investigation.replay)
        if len(input_json) > self.settings.max_input_chars:
            raise LiveModelLimitExceeded("The model input exceeds the configured limit")
        if self.settings.maximum_request_cost(len(input_json)) > self.settings.max_estimated_cost_usd:
            raise LiveModelLimitExceeded("The request exceeds the configured cost ceiling")

        retries_before = self.executor.retry_count
        model_started = time.perf_counter()

        def run_model() -> ModelRunnerResult:
            return self.runner.run(
                prompt=self.prompt,
                input_json=input_json,
                settings=self.settings,
                trace_id=investigation.trace_id,
            )

        try:
            result = self.executor.execute(run_model)
        except CircuitOpenError:
            raise LiveModelLimitExceeded(
                "The private model circuit is cooling down"
            ) from None
        except TimeoutError:
            raise LiveModelTimeout("The model provider timed out") from None
        except ConnectionError:
            raise LiveModelProviderFailure("The model provider connection failed") from None

        model_latency = (time.perf_counter() - model_started) * 1000
        draft = self._redacted_draft(result.draft)
        combined_text = json.dumps(
            draft.model_dump(mode="json"), sort_keys=True
        ).casefold()
        prohibited = [
            conclusion
            for conclusion in case.prohibited_conclusions
            if conclusion.casefold() in combined_text
        ]
        if prohibited:
            raise LiveModelOutputFailure("The model output included a prohibited conclusion")

        try:
            escalation = EscalationPackage(
                escalation_id=f"esc_{investigation.investigation_id}",
                ticket_id=case.case_id,
                summary=draft.summary,
                impact=draft.impact,
                evidence=case.evidence,
                reproduction_steps=draft.reproduction_steps,
                suspected_component=draft.suspected_component,
                recommended_next_action=draft.recommended_next_action,
                confirmed_claims=draft.confirmed_claims,
                hypotheses=draft.hypotheses,
                claim_evidence=draft.claim_evidence,
                narrative_evidence=draft.narrative_evidence,
                trace_id=investigation.trace_id,
            )
        except ValidationError:
            raise LiveModelOutputFailure(
                "The model output did not satisfy evidence citation requirements"
            ) from None

        usage = result.usage
        cost = self.estimated_cost(usage)
        if cost > self.settings.max_estimated_cost_usd:
            raise LiveModelLimitExceeded("The run exceeded the configured cost ceiling")
        metadata = ModelRunMetadata(
            model=self.settings.model,
            prompt_id=PROMPT_ID,
            prompt_version=PROMPT_VERSION,
            prompt_sha256=self.prompt_sha256,
            usage=usage,
            estimated_cost_usd=cost,
            pricing_catalog_version=PRICING_CATALOG_VERSION,
        )
        provenance = RunProvenance(
            execution_mode=ExecutionMode.MODEL,
            tool_results=ToolResultProvenance.RECORDED,
            model_output=output_provenance,
            parent_replay_id=parent_replay_id,
        )
        exchanges = [
            exchange.model_copy(
                update={"result_provenance": ToolResultProvenance.RECORDED}
            )
            for exchange in investigation.replay.tool_exchanges
        ]
        investigation.escalation = escalation
        investigation.evidence = case.evidence
        investigation.investigation_steps = draft.investigation_steps
        investigation.confirmed_claims = draft.confirmed_claims
        investigation.hypotheses = draft.hypotheses
        investigation.escalation_decision = draft.escalation_decision
        investigation.provenance = provenance
        investigation.model_run = metadata
        investigation.metrics.latency_ms += model_latency
        investigation.metrics.retries += self.executor.retry_count - retries_before
        investigation.metrics.token_usage = usage
        investigation.metrics.estimated_cost_usd = cost
        investigation.metrics.circuit_status = self.executor.circuit_status
        if investigation.tool_runs:
            investigation.tool_runs[0].detail = (
                "Recorded evidence snapshot supplied to the model; no model tools were available"
            )
        recorded_output = RecordedInvestigationOutput(
            evidence=investigation.evidence,
            investigation_steps=investigation.investigation_steps,
            confirmed_claims=investigation.confirmed_claims,
            hypotheses=investigation.hypotheses,
            tool_runs=investigation.tool_runs,
            metrics=investigation.metrics,
            escalation_decision=investigation.escalation_decision,
            escalation=investigation.escalation,
        )
        investigation.replay = investigation.replay.model_copy(
            update={
                "replay_id": f"replay_{investigation.investigation_id}",
                "trace_id": investigation.trace_id,
                "approvals": [],
                "tool_exchanges": exchanges,
                "token_usage": {
                    "input": usage.input_tokens,
                    "cached_input": usage.cached_input_tokens,
                    "output": usage.output_tokens,
                    "total": usage.total_tokens,
                },
                "estimated_cost_usd": cost,
                "generated_model_output": True,
                "provenance": provenance,
                "model_run": metadata,
                "model_output": draft.model_dump(mode="json"),
                "recorded_output": recorded_output.model_dump(mode="json"),
                "integrity": None,
            },
            deep=True,
        ).with_integrity()
        return self._redacted_investigation(investigation)

    @staticmethod
    def estimated_cost(usage: TokenUsage) -> float:
        uncached = max(0, usage.input_tokens - usage.cached_input_tokens)
        cost = (
            uncached * INPUT_USD_PER_MILLION
            + usage.cached_input_tokens * CACHED_INPUT_USD_PER_MILLION
            + usage.output_tokens * OUTPUT_USD_PER_MILLION
        ) / 1_000_000
        return round(cost, 8)
