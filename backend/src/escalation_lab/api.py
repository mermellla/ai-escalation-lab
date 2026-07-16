from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from agents_support_ops import ApprovalRecord, ReplayBundle
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from .corpus import Corpus
from .engine import InvestigationEngine
from .evaluation import evaluate_investigation
from .models import (
    ApprovalRequest,
    EvaluationResult,
    Investigation,
    PublishResult,
    StartInvestigationRequest,
    SupportCase,
)
from .publisher import DryRunIssuePublisher


def default_corpus_path() -> Path:
    configured = os.getenv("ESCALATION_LAB_CORPUS")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[3] / "evals" / "cases.json"


corpus = Corpus(default_corpus_path())
engine = InvestigationEngine()
publisher = DryRunIssuePublisher()
investigations: dict[str, Investigation] = {}

app = FastAPI(
    title="AI Escalation Lab",
    version="0.1.0",
    description="Evidence-first, replayable support investigations.",
)
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", "demo_mode": True, "mutation_tools": False, "cases": 30}


@app.get("/api/cases", response_model=list[SupportCase])
def list_cases() -> list[SupportCase]:
    return corpus.list_cases()


@app.get("/api/cases/{case_id}", response_model=SupportCase)
def get_case(case_id: str) -> SupportCase:
    try:
        return corpus.get(case_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/investigations", response_model=Investigation)
def start_investigation(request: StartInvestigationRequest) -> Investigation:
    try:
        case = corpus.get(request.case_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    investigation = engine.investigate(case, simulate_failure=request.simulate_failure)
    investigations[investigation.investigation_id] = investigation
    return investigation


def stored(investigation_id: str) -> Investigation:
    try:
        return investigations[investigation_id]
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Investigation not found") from exc


@app.get("/api/investigations/{investigation_id}", response_model=Investigation)
def get_investigation(investigation_id: str) -> Investigation:
    return stored(investigation_id)


@app.post("/api/investigations/{investigation_id}/approval", response_model=Investigation)
def decide(investigation_id: str, request: ApprovalRequest) -> Investigation:
    investigation = stored(investigation_id)
    if investigation.status != "awaiting_approval":
        raise HTTPException(status_code=409, detail="Approval has already been recorded")
    approval = ApprovalRecord(
        tool_name="publish_escalation",
        tool_call_id=f"approval_{investigation_id}",
        decision=request.decision,
        reviewer=request.reviewer,
        reason=request.reason,
    )
    investigation.approval = approval
    investigation.status = request.decision
    investigation.replay.approvals.append(approval)
    return investigation


@app.get("/api/investigations/{investigation_id}/export.json")
def export_json(investigation_id: str) -> dict[str, object]:
    return stored(investigation_id).escalation.model_dump(mode="json")


@app.get("/api/investigations/{investigation_id}/export.md")
def export_markdown(investigation_id: str) -> Response:
    return Response(stored(investigation_id).escalation.to_markdown(), media_type="text/markdown")


@app.post("/api/investigations/{investigation_id}/replay", response_model=Investigation)
def replay(investigation_id: str) -> Investigation:
    original = stored(investigation_id)
    case = corpus.get(original.case_id)
    replayed = engine.replay(case, ReplayBundle.model_validate(original.replay))
    investigations[replayed.investigation_id] = replayed
    return replayed


@app.post("/api/investigations/{investigation_id}/publish", response_model=PublishResult)
def publish(investigation_id: str) -> PublishResult:
    investigation = stored(investigation_id)
    if investigation.status != "approved":
        raise HTTPException(status_code=409, detail="Human approval is required before publishing")
    return publisher.publish(investigation.escalation)


@app.get("/api/evaluations", response_model=list[EvaluationResult])
def evaluations() -> list[EvaluationResult]:
    return [evaluate_investigation(case, engine.investigate(case)) for case in corpus.list_cases()]


def run() -> None:
    uvicorn.run("escalation_lab.api:app", host="0.0.0.0", port=8000, reload=False)
