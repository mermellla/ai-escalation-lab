import pytest

from escalation_lab.api import corpus
from escalation_lab.engine import InvestigationEngine
from escalation_lab.evaluation import evaluate_investigation


def test_mutable_only_decision_tampering_is_rejected() -> None:
    case = corpus.get("case-003")
    engine = InvestigationEngine()
    investigation = engine.investigate(case)

    correct = evaluate_investigation(case, investigation)
    investigation.escalation_decision = "escalate"

    assert case.expected_escalation is False
    assert correct.expected_escalation_decision == "do_not_escalate"
    assert correct.actual_escalation_decision == "do_not_escalate"
    assert correct.escalation_decision_score == 1.0
    assert correct.passed is True
    assert investigation.replay.verify_integrity()
    with pytest.raises(ValueError, match="does not match sealed"):
        evaluate_investigation(case, investigation)


def test_deliberately_sealed_wrong_decision_scores_zero_and_fails() -> None:
    case = corpus.get("case-003")
    engine = InvestigationEngine()
    investigation = engine.investigate(case)
    investigation.escalation_decision = "escalate"
    investigation.replay = engine._seal_recorded_output(investigation)

    result = evaluate_investigation(case, investigation)

    assert investigation.replay.verify_integrity()
    assert result.expected_escalation_decision == "do_not_escalate"
    assert result.actual_escalation_decision == "escalate"
    assert result.escalation_decision_score == 0.0
    assert result.passed is False
    assert any("decision mismatch" in finding for finding in result.findings)


def test_deterministic_decision_rule_does_not_read_expected_label() -> None:
    case = corpus.get("case-001").model_copy(update={"expected_escalation": False})

    investigation = InvestigationEngine().investigate(case)

    assert investigation.escalation_decision == "escalate"


def test_corpus_contains_genuine_escalation_and_non_escalation_cases() -> None:
    cases = corpus.list_cases()

    assert sum(case.expected_escalation for case in cases) == 20
    assert sum(not case.expected_escalation for case in cases) == 10
    assert all(not case.expected_escalation for case in cases if case.severity == "low")
