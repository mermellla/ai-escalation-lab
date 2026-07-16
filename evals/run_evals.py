from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ai-escalation-lab" / "backend" / "src"))
sys.path.insert(0, str(ROOT / "agents-support-ops" / "src"))

from escalation_lab.corpus import Corpus  # noqa: E402
from escalation_lab.engine import InvestigationEngine  # noqa: E402
from escalation_lab.evaluation import evaluate_investigation  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AI Escalation Lab regression cases")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true")
    group.add_argument("--case")
    group.add_argument("--category")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args()

    corpus = Corpus(Path(__file__).with_name("cases.json"))
    selected = corpus.list_cases()
    if args.case:
        selected = [corpus.get(args.case)]
    elif args.category:
        selected = [case for case in selected if case.category == args.category]

    engine = InvestigationEngine()
    results = []
    baseline_results = []
    for case in selected:
        baseline_results.append(evaluate_investigation(case, engine.baseline(case)))
        investigation = engine.investigate(case)
        results.append(evaluate_investigation(case, investigation))

    average = sum(result.total_score for result in results) / len(results) if results else 0
    baseline_average = (
        sum(result.total_score for result in baseline_results) / len(baseline_results)
        if baseline_results
        else 0
    )
    payload = {
        "schema_version": "1.0",
        "cases": len(results),
        "average_score": round(average, 3),
        "baseline_score": round(baseline_average, 3),
        "improvement_points": round((average - baseline_average) * 100, 1),
        "passed": all(result.passed for result in results),
        "results": [result.model_dump(mode="json") for result in results],
    }
    if args.format == "json":
        print(json.dumps(payload, indent=2))
    else:
        print(
            f"Evaluation: {payload['cases']} cases | baseline {baseline_average:.1%} | "
            f"current {average:.1%} | improvement {payload['improvement_points']:+.1f} points | "
            f"passed={payload['passed']}"
        )
        for result in results:
            print(f"  {result.case_id}: {result.total_score:.1%} {'PASS' if result.passed else 'FAIL'}")
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
