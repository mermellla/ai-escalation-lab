from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def _load_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("evaluation report must be a JSON object")
    return payload


def validate_checksum(report_path: Path, checksum_path: Path) -> None:
    fields = checksum_path.read_text(encoding="utf-8").strip().split()
    if not fields:
        raise ValueError("checksum file is empty")
    expected = fields[0].casefold()
    actual = hashlib.sha256(report_path.read_bytes()).hexdigest()
    if expected != actual:
        raise ValueError("evaluation report checksum does not match")


def _validate_result_set(
    name: str, results: object, *, expected_cases: int
) -> set[str]:
    if not isinstance(results, list) or len(results) != expected_cases:
        raise ValueError(f"{name} must contain exactly {expected_cases} records")
    case_ids: set[str] = set()
    for result in results:
        if not isinstance(result, dict):
            raise ValueError(f"{name} contains a non-object record")
        case_id = result.get("case_id")
        if not isinstance(case_id, str) or not case_id:
            raise ValueError(f"{name} contains a record without a case ID")
        if case_id in case_ids:
            raise ValueError(f"{name} contains duplicate case ID {case_id}")
        case_ids.add(case_id)
        required_fields = {
            "evidence_coverage",
            "investigation_completeness",
            "unsupported_claim_score",
            "expected_escalation_decision",
            "actual_escalation_decision",
            "escalation_decision_score",
            "latency_ms",
            "retries",
            "estimated_cost_usd",
            "findings",
        }
        if missing := required_fields - result.keys():
            raise ValueError(
                f"{name} case {case_id} is missing fields: {', '.join(sorted(missing))}"
            )
        expected_decision = result["expected_escalation_decision"]
        actual_decision = result["actual_escalation_decision"]
        if expected_decision not in {"escalate", "do_not_escalate"} or actual_decision not in {
            "escalate",
            "do_not_escalate",
        }:
            raise ValueError(f"{name} case {case_id} has an invalid escalation decision")
        correct_decision = expected_decision == actual_decision
        if result["escalation_decision_score"] != (1.0 if correct_decision else 0.0):
            raise ValueError(f"{name} case {case_id} has an inconsistent decision score")
        provenance = result.get("provenance")
        if provenance != {
            "execution_mode": "deterministic",
            "evaluation": "deterministic",
            "model_output": "not_used",
        }:
            raise ValueError(f"{name} case {case_id} has non-deterministic provenance")
    return case_ids


def validate_report(
    report_path: Path,
    checksum_path: Path,
    corpus_path: Path,
    *,
    expected_cases: int = 30,
) -> None:
    validate_checksum(report_path, checksum_path)
    payload = _load_object(report_path)
    if payload.get("schema_version") != "1.1":
        raise ValueError("evaluation report schema_version must be 1.1")
    if payload.get("evaluation_mode") != "deterministic":
        raise ValueError("evaluation_mode must be deterministic")
    if payload.get("cases") != expected_cases:
        raise ValueError(f"report cases must equal {expected_cases}")
    expected_corpus_digest = hashlib.sha256(corpus_path.read_bytes()).hexdigest()
    if payload.get("corpus_sha256") != expected_corpus_digest:
        raise ValueError("evaluation report corpus digest does not match the checked-out corpus")
    provenance = payload.get("provenance")
    if not isinstance(provenance, dict) or any(
        (
            provenance.get("execution_mode") != "deterministic",
            provenance.get("evaluation") != "deterministic",
            provenance.get("model_output") != "not_used",
            provenance.get("model") is not None,
            provenance.get("prompt") is not None,
        )
    ):
        raise ValueError("evaluation report provenance must prove a credential-free run")
    baseline_ids = _validate_result_set(
        "baseline_results", payload.get("baseline_results"), expected_cases=expected_cases
    )
    current_ids = _validate_result_set(
        "results", payload.get("results"), expected_cases=expected_cases
    )
    if baseline_ids != current_ids:
        raise ValueError("baseline and current result sets contain different case IDs")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate downloaded deterministic evaluation release evidence"
    )
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--checksum", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--expected-cases", type=int, default=30)
    args = parser.parse_args()
    try:
        validate_report(
            args.report,
            args.checksum,
            args.corpus,
            expected_cases=args.expected_cases,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(f"Validated {args.expected_cases} baseline and current evaluation records.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
