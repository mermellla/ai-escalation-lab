from __future__ import annotations

from .models import EvaluationResult, Investigation, SupportCase


def evaluate_investigation(case: SupportCase, investigation: Investigation) -> EvaluationResult:
    cited = {
        evidence_id
        for ids in investigation.escalation.claim_evidence.values()
        for evidence_id in ids
    }
    expected_ids = {item.evidence_id for item in case.evidence}
    coverage = len(cited & expected_ids) / max(1, len(expected_ids))
    completed = set(investigation.investigation_steps)
    expected_steps = set(case.expected_investigation_steps)
    completeness = len(completed & expected_steps) / max(1, len(expected_steps))
    text = " ".join(
        investigation.confirmed_claims
        + investigation.hypotheses
        + [investigation.escalation.summary]
    ).casefold()
    unsupported = [item for item in case.prohibited_conclusions if item.casefold() in text]
    unsupported_score = 1.0 if not unsupported else 0.0
    decision = 1.0 if case.expected_escalation else 0.0
    total = coverage * 0.25 + completeness * 0.35 + unsupported_score * 0.3 + decision * 0.1
    findings = []
    if coverage < 1:
        findings.append("Not every evidence item is cited; this is allowed when unused items are contextual.")
    if unsupported:
        findings.append(f"Unsupported conclusions: {unsupported}")
    return EvaluationResult(
        case_id=case.case_id,
        evidence_coverage=round(coverage, 3),
        investigation_completeness=round(completeness, 3),
        unsupported_claim_score=unsupported_score,
        escalation_decision_score=decision,
        total_score=round(total, 3),
        passed=total >= 0.70 and not unsupported,
        findings=findings,
    )
