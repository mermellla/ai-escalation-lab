from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ai-escalation-lab" / "backend" / "src"))
sys.path.insert(0, str(ROOT / "agents-support-ops" / "src"))

from escalation_lab.corpus import Corpus  # noqa: E402
from escalation_lab import __version__ as engine_version  # noqa: E402
from escalation_lab.engine import InvestigationEngine  # noqa: E402
from escalation_lab.evaluation import evaluate_investigation  # noqa: E402


def git_value(*args: str, fallback: str) -> str:
    try:
        return subprocess.check_output(
            ["git", *args], cwd=Path(__file__).resolve().parents[1], text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return fallback


def result_payload(case, result, investigation) -> dict[str, object]:
    return {
        **result.model_dump(mode="json"),
        "category": case.category,
        "latency_ms": round(investigation.metrics.latency_ms, 3),
        "retries": investigation.metrics.retries,
        "estimated_cost_usd": investigation.metrics.estimated_cost_usd,
        "provenance": {
            "execution_mode": "deterministic",
            "evaluation": "deterministic",
            "model_output": "not_used",
        },
    }


def category_payload(current: list[dict[str, object]], baseline: list[dict[str, object]]) -> dict:
    categories: dict[str, dict[str, object]] = {}
    for category in sorted({str(item["category"]) for item in current}):
        current_items = [item for item in current if item["category"] == category]
        baseline_items = [item for item in baseline if item["category"] == category]
        current_score = sum(float(item["total_score"]) for item in current_items) / len(
            current_items
        )
        baseline_score = sum(float(item["total_score"]) for item in baseline_items) / len(
            baseline_items
        )
        categories[category] = {
            "cases": len(current_items),
            "average_score": round(current_score, 3),
            "baseline_score": round(baseline_score, 3),
            "improvement_points": round((current_score - baseline_score) * 100, 1),
            "passed": all(bool(item["passed"]) for item in current_items),
        }
    return categories


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AI Escalation Lab regression cases")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true")
    group.add_argument("--case")
    group.add_argument("--category")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--output", type=Path)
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
        baseline_investigation = engine.baseline(case)
        baseline_results.append(
            result_payload(
                case,
                evaluate_investigation(case, baseline_investigation),
                baseline_investigation,
            )
        )
        investigation = engine.investigate(case)
        results.append(
            result_payload(case, evaluate_investigation(case, investigation), investigation)
        )

    average = sum(float(result["total_score"]) for result in results) / len(results) if results else 0
    baseline_average = (
        sum(float(result["total_score"]) for result in baseline_results) / len(baseline_results)
        if baseline_results
        else 0
    )
    corpus_path = Path(__file__).with_name("cases.json")
    payload = {
        "schema_version": "1.1",
        "generated_at": datetime.now(UTC).isoformat(),
        "git": {
            "sha": os.getenv("GITHUB_SHA")
            or git_value("rev-parse", "HEAD", fallback="unknown"),
            "ref": os.getenv("GITHUB_REF_NAME")
            or git_value("rev-parse", "--abbrev-ref", "HEAD", fallback="unknown"),
        },
        "engine_version": engine_version,
        "corpus_sha256": hashlib.sha256(corpus_path.read_bytes()).hexdigest(),
        "evaluation_mode": "deterministic",
        "cases": len(results),
        "average_score": round(average, 3),
        "baseline_score": round(baseline_average, 3),
        "improvement_points": round((average - baseline_average) * 100, 1),
        "passed": all(bool(result["passed"]) for result in results),
        "categories": category_payload(results, baseline_results),
        "baseline_results": baseline_results,
        "results": results,
        "provenance": {
            "execution_mode": "deterministic",
            "tool_results": "executed",
            "evaluation": "deterministic",
            "model_output": "not_used",
            "model": None,
            "prompt": None,
        },
    }
    encoded = json.dumps(payload, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    if args.format == "json":
        print(encoded, end="")
    else:
        print(
            f"Evaluation: {payload['cases']} cases | baseline {baseline_average:.1%} | "
            f"current {average:.1%} | improvement {payload['improvement_points']:+.1f} points | "
            f"passed={payload['passed']}"
        )
        for result in results:
            score = float(result["total_score"])
            status = "PASS" if result["passed"] else "FAIL"
            print(f"  {result['case_id']}: {score:.1%} {status}")
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
