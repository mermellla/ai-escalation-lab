import json
import hashlib
import subprocess
import sys
from pathlib import Path


def test_raw_evaluation_report_contains_baseline_and_current_results(tmp_path) -> None:
    root = Path(__file__).resolve().parents[2]
    output = tmp_path / "evaluation-report.json"
    completed = subprocess.run(
        [
            sys.executable,
            str(root / "evals" / "run_evals.py"),
            "--all",
            "--output",
            str(output),
        ],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1.1"
    assert payload["evaluation_mode"] == "deterministic"
    assert len(payload["results"]) == 30
    assert len(payload["baseline_results"]) == 30
    assert len(payload["categories"]) == 10
    assert len(payload["corpus_sha256"]) == 64
    assert payload["provenance"]["model"] is None

    checksum = tmp_path / "evaluation-report.json.sha256"
    checksum.write_text(
        f"{hashlib.sha256(output.read_bytes()).hexdigest()}  {output.name}\n",
        encoding="utf-8",
    )
    validation = subprocess.run(
        [
            sys.executable,
            str(root / "evals" / "validate_evaluation_artifact.py"),
            "--report",
            str(output),
            "--checksum",
            str(checksum),
            "--corpus",
            str(root / "evals" / "cases.json"),
        ],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    assert validation.returncode == 0, validation.stderr


def test_artifact_validator_rejects_incomplete_download(tmp_path) -> None:
    root = Path(__file__).resolve().parents[2]
    report = tmp_path / "evaluation-report.json"
    generated = subprocess.run(
        [
            sys.executable,
            str(root / "evals" / "run_evals.py"),
            "--all",
            "--output",
            str(report),
        ],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    assert generated.returncode == 0, generated.stderr
    payload = json.loads(report.read_text(encoding="utf-8"))
    payload["results"].pop()
    report.write_text(json.dumps(payload), encoding="utf-8")
    checksum = tmp_path / "evaluation-report.json.sha256"
    checksum.write_text(
        f"{hashlib.sha256(report.read_bytes()).hexdigest()}  {report.name}\n",
        encoding="utf-8",
    )

    validation = subprocess.run(
        [
            sys.executable,
            str(root / "evals" / "validate_evaluation_artifact.py"),
            "--report",
            str(report),
            "--checksum",
            str(checksum),
            "--corpus",
            str(root / "evals" / "cases.json"),
        ],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )

    assert validation.returncode != 0
    assert "exactly 30 records" in validation.stderr


def test_artifact_validator_rejects_checksum_mismatch(tmp_path) -> None:
    root = Path(__file__).resolve().parents[2]
    report = tmp_path / "evaluation-report.json"
    checksum = tmp_path / "evaluation-report.json.sha256"
    report.write_text("{}\n", encoding="utf-8")
    checksum.write_text(f"{'0' * 64}  {report.name}\n", encoding="utf-8")

    validation = subprocess.run(
        [
            sys.executable,
            str(root / "evals" / "validate_evaluation_artifact.py"),
            "--report",
            str(report),
            "--checksum",
            str(checksum),
            "--corpus",
            str(root / "evals" / "cases.json"),
        ],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )

    assert validation.returncode != 0
    assert "checksum does not match" in validation.stderr
