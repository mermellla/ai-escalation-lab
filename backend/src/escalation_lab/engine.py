from __future__ import annotations

import time
import uuid

from agents_support_ops import (
    EscalationPackage,
    FailurePolicy,
    ReplayBundle,
    ToolExchange,
    ToolExecutor,
)

from .models import Investigation, InvestigationMetrics, SupportCase, ToolRun


class InvestigationEngine:
    """Deterministic evidence engine used by the credential-free public demo."""

    def investigate(self, case: SupportCase, *, simulate_failure: bool = False) -> Investigation:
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
        escalation = EscalationPackage(
            escalation_id=f"esc_{case.case_id}",
            ticket_id=case.case_id,
            summary=case.customer_report,
            impact=f"The {case.severity}-severity report is reproducible in the seeded case.",
            evidence=case.evidence,
            reproduction_steps=case.expected_investigation_steps,
            suspected_component=case.suspected_component,
            recommended_next_action=(
                f"Review the {case.suspected_component} using the cited evidence, then decide whether "
                "to repair data or change the service behavior."
            ),
            confirmed_claims=confirmed,
            hypotheses=hypotheses,
            claim_evidence=claim_evidence,
            trace_id=trace_id,
        )
        exchange = ToolExchange(
            tool_call_id=f"tool_{uuid.uuid4().hex[:12]}",
            tool_name="inspect_case_evidence",
            arguments={"case_id": case.case_id},
            result=detail,
            attempt=calls,
            latency_ms=tool_latency,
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
            token_usage={"input": 0, "output": 0},
            estimated_cost_usd=0,
            generated_model_output=False,
        )
        latency = (time.perf_counter() - started) * 1000
        return Investigation(
            investigation_id=investigation_id,
            case_id=case.case_id,
            trace_id=trace_id,
            status="awaiting_approval",
            evidence=case.evidence,
            investigation_steps=case.expected_investigation_steps,
            confirmed_claims=confirmed,
            hypotheses=hypotheses,
            tool_runs=[
                ToolRun(
                    tool_name="inspect_case_evidence",
                    status="retried" if executor.retry_count else "succeeded",
                    attempts=calls,
                    latency_ms=tool_latency,
                    detail=detail,
                )
            ],
            metrics=InvestigationMetrics(
                latency_ms=latency,
                retries=executor.retry_count,
                token_usage=0,
                estimated_cost_usd=0,
                circuit_status=executor.circuit_status,
            ),
            escalation=escalation,
            replay=replay,
        )

    def replay(self, case: SupportCase, bundle: ReplayBundle) -> Investigation:
        replayed = self.investigate(case)
        replayed.trace_id = bundle.trace_id
        replayed.escalation.trace_id = bundle.trace_id
        replayed.replay = bundle
        replayed.tool_runs[0].detail = "Replayed recorded tool result without live tool access"
        replayed.tool_runs[0].attempts = bundle.tool_exchanges[0].attempt
        replayed.metrics.retries = max(0, bundle.tool_exchanges[0].attempt - 1)
        if bundle.approvals:
            replayed.approval = bundle.approvals[-1]
            replayed.status = bundle.approvals[-1].decision
        return replayed

    def baseline(self, case: SupportCase) -> Investigation:
        """A deliberately simple ticket-summary baseline used for regression comparison."""
        investigation = self.investigate(case)
        investigation.investigation_steps = case.expected_investigation_steps[:1]
        investigation.confirmed_claims = []
        investigation.hypotheses = ["The report may require engineering review."]
        investigation.escalation.confirmed_claims = []
        investigation.escalation.claim_evidence = {}
        investigation.escalation.hypotheses = investigation.hypotheses
        return investigation
