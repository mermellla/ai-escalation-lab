from escalation_lab.api import corpus, engine
from escalation_lab.evaluation import evaluate_investigation


def test_corpus_contains_thirty_versioned_cases() -> None:
    cases = corpus.list_cases()
    assert len(cases) == 30
    assert all(case.schema_version == "1.0" for case in cases)
    assert len({case.category for case in cases}) == 10


def test_all_seeded_cases_pass_regression_gate() -> None:
    for case in corpus.list_cases():
        result = evaluate_investigation(case, engine.investigate(case))
        assert result.passed, result


def test_evidence_engine_improves_over_summary_baseline() -> None:
    case = corpus.get("case-001")
    baseline = evaluate_investigation(case, engine.baseline(case))
    current = evaluate_investigation(case, engine.investigate(case))
    assert current.total_score - baseline.total_score >= 0.30
