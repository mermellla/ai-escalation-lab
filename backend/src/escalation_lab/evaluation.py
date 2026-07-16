from __future__ import annotations

from typing import Literal

from pydantic import ValidationError

from .models import (
    EvaluationResult,
    Investigation,
    RecordedInvestigationOutput,
    SupportCase,
)


def sealed_evaluation_output(investigation: Investigation) -> RecordedInvestigationOutput:
    """Return the integrity-covered result after checking the public view matches it."""

    if not investigation.replay.verify_integrity():
        raise ValueError("Replay bundle integrity verification failed")
    if investigation.replay.recorded_output is None:
        raise ValueError("Replay bundle does not contain sealed recorded output")
    try:
        recorded = RecordedInvestigationOutput.model_validate(
            investigation.replay.recorded_output
        )
        public_output = RecordedInvestigationOutput(
            evidence=investigation.evidence,
            investigation_steps=investigation.investigation_steps,
            confirmed_claims=investigation.confirmed_claims,
            hypotheses=investigation.hypotheses,
            tool_runs=investigation.tool_runs,
            metrics=investigation.metrics,
            escalation_decision=investigation.escalation_decision,
            escalation=investigation.escalation,
        )
    except ValidationError:
        raise ValueError("Investigation recorded output is invalid") from None
    if public_output != recorded:
        raise ValueError("Investigation result does not match sealed recorded output")
    return recorded


def evaluate_investigation(case: SupportCase, investigation: Investigation) -> EvaluationResult:
    recorded = sealed_evaluation_output(investigation)
    cited = {
        evidence_id
        for ids in (
            list(recorded.escalation.claim_evidence.values())
            + list(recorded.escalation.narrative_evidence.values())
        )
        for evidence_id in ids
    }
    expected_ids = {item.evidence_id for item in case.evidence}
    coverage = len(cited & expected_ids) / max(1, len(expected_ids))
    completed = set(recorded.investigation_steps)
    expected_steps = set(case.expected_investigation_steps)
    completeness = len(completed & expected_steps) / max(1, len(expected_steps))
    text = " ".join(
        recorded.confirmed_claims
        + recorded.hypotheses
        + [
            recorded.escalation.summary,
            recorded.escalation.impact,
            recorded.escalation.suspected_component,
            recorded.escalation.recommended_next_action,
            *recorded.escalation.reproduction_steps,
        ]
    ).casefold()
    unsupported = [item for item in case.prohibited_conclusions if item.casefold() in text]
    unsupported_score = 1.0 if not unsupported else 0.0
    expected_decision: Literal["escalate", "do_not_escalate"] = (
        "escalate" if case.expected_escalation else "do_not_escalate"
    )
    decision = 1.0 if recorded.escalation_decision == expected_decision else 0.0
    total = coverage * 0.25 + completeness * 0.35 + unsupported_score * 0.3 + decision * 0.1
    findings = []
    if coverage < 1:
        findings.append("Not every evidence item is cited; this is allowed when unused items are contextual.")
    if unsupported:
        findings.append(f"Unsupported conclusions: {unsupported}")
    if not decision:
        findings.append(
            "Escalation decision mismatch: "
            f"expected {expected_decision}, got {recorded.escalation_decision}."
        )
    return EvaluationResult(
        case_id=case.case_id,
        evidence_coverage=round(coverage, 3),
        investigation_completeness=round(completeness, 3),
        unsupported_claim_score=unsupported_score,
        expected_escalation_decision=expected_decision,
        actual_escalation_decision=recorded.escalation_decision,
        escalation_decision_score=decision,
        total_score=round(total, 3),
        passed=total >= 0.70 and not unsupported and decision == 1.0,
        findings=findings,
    )
