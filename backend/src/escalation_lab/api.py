from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, TypeVar

import uvicorn
from agents_support_ops import ApprovalRecord, Redactor
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from .corpus import Corpus
from .engine import InvestigationEngine
from .evaluation import evaluate_investigation
from .adapters import OpenAIInvestigationAdapter
from .config import (
    PROMPT_ID,
    PROMPT_VERSION,
    LiveModelLimitExceeded,
    LiveModelOutputFailure,
    LiveModelProviderFailure,
    LiveModelSettings,
    LiveModelTimeout,
    LiveModelUnavailable,
    ModelExecutionGate,
)
from .models import (
    ApprovalRequest,
    Capabilities,
    EvaluationResult,
    Investigation,
    ModelCapability,
    PublishResult,
    StartInvestigationRequest,
    SupportCase,
)
from .publisher import DryRunIssuePublisher
from .store import InvestigationStore

T = TypeVar("T")

os.environ.setdefault("OPENAI_AGENTS_TRACE_INCLUDE_SENSITIVE_DATA", "0")
os.environ.setdefault("OPENAI_AGENTS_DONT_LOG_MODEL_DATA", "1")
os.environ.setdefault("OPENAI_AGENTS_DONT_LOG_TOOL_DATA", "1")


def default_corpus_path() -> Path:
    configured = os.getenv("ESCALATION_LAB_CORPUS")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[3] / "evals" / "cases.json"


corpus = Corpus(default_corpus_path())
engine = InvestigationEngine()
publisher = DryRunIssuePublisher()
live_model_settings = LiveModelSettings.from_env()
model_gate = ModelExecutionGate(live_model_settings)
investigations = InvestigationStore()
persistence_redactor = Redactor()
_model_adapter: OpenAIInvestigationAdapter | None = None

app = FastAPI(
    title="AI Escalation Lab",
    version="0.2.0",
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


@app.get("/api/capabilities", response_model=Capabilities)
def capabilities() -> Capabilities:
    return Capabilities(
        execution_modes=["deterministic", "model"],
        live_model=ModelCapability(
            enabled=live_model_settings.available,
            model=live_model_settings.model,
            prompt_id=PROMPT_ID,
            prompt_version=PROMPT_VERSION,
        ),
    )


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
    if request.mode == "model":
        investigation = execute_private_model(
            len(case.model_dump_json()),
            lambda: model_adapter().investigate(
                case, simulate_failure=request.simulate_failure
            ),
        )
    else:
        investigation = engine.investigate(case, simulate_failure=request.simulate_failure)
    investigations.put(investigation)
    return investigation


def stored(investigation_id: str) -> Investigation:
    try:
        return investigations.get(investigation_id)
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
    safe_request = ApprovalRequest.model_validate(
        persistence_redactor.redact(request.model_dump(mode="json"))
    )
    approval = ApprovalRecord(
        tool_name="publish_escalation",
        tool_call_id=f"approval_{investigation_id}",
        decision=safe_request.decision,
        reviewer=safe_request.reviewer,
        reason=safe_request.reason,
    )
    investigation.approval = approval
    investigation.status = safe_request.decision
    investigation.replay.approvals.append(approval)
    investigation.replay.integrity = None
    investigation.replay = investigation.replay.with_integrity()
    return investigation


@app.get("/api/investigations/{investigation_id}/export.json")
def export_json(investigation_id: str) -> dict[str, object]:
    investigation = stored(investigation_id)
    return {
        "escalation": investigation.escalation.model_dump(mode="json"),
        "provenance": investigation.provenance.model_dump(mode="json"),
        "model_run": (
            investigation.model_run.model_dump(mode="json")
            if investigation.model_run
            else None
        ),
        "token_usage": investigation.metrics.token_usage.model_dump(mode="json"),
        "estimated_cost_usd": investigation.metrics.estimated_cost_usd,
    }


@app.get("/api/investigations/{investigation_id}/export.md")
def export_markdown(investigation_id: str) -> Response:
    investigation = stored(investigation_id)
    provenance = investigation.provenance
    model_run = investigation.model_run
    model_lines = "- Model: not used\n- Prompt: not used"
    if model_run:
        model_lines = (
            f"- Model: `{model_run.provider}/{model_run.model}`\n"
            f"- Prompt: `{model_run.prompt_id}@{model_run.prompt_version}` "
            f"(`{model_run.prompt_sha256[:12]}`)\n"
            f"- Tokens: {model_run.usage.total_tokens}\n"
            f"- Estimated cost: ${model_run.estimated_cost_usd:.6f} "
            f"({model_run.pricing_catalog_version})"
        )
    operational = (
        "\n\n## Run provenance\n\n"
        f"- Execution: `{provenance.execution_mode}`\n"
        f"- Tool results: `{provenance.tool_results}`\n"
        f"- Evaluation: `{provenance.evaluation}`\n"
        f"- Model output: `{provenance.model_output}`\n"
        f"{model_lines}\n"
    )
    return Response(
        investigation.escalation.to_markdown() + operational,
        media_type="text/markdown",
    )


@app.post("/api/investigations/{investigation_id}/replay", response_model=Investigation)
def replay(investigation_id: str) -> Investigation:
    original = stored(investigation_id)
    try:
        replayed = engine.replay(original)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="Replay integrity verification failed") from exc
    investigations.put(replayed)
    return replayed


@app.post("/api/investigations/{investigation_id}/regenerate", response_model=Investigation)
def regenerate(investigation_id: str) -> Investigation:
    original = stored(investigation_id)
    case = corpus.get(original.case_id)
    regenerated = execute_private_model(
        len(original.replay.model_dump_json()),
        lambda: model_adapter().regenerate(case, original),
    )
    investigations.put(regenerated)
    return regenerated


@app.post("/api/investigations/{investigation_id}/publish", response_model=PublishResult)
def publish(investigation_id: str) -> PublishResult:
    investigation = stored(investigation_id)
    if investigation.status != "approved":
        raise HTTPException(status_code=409, detail="Human approval is required before publishing")
    return publisher.publish(investigation.escalation)


@app.get("/api/evaluations", response_model=list[EvaluationResult])
def evaluations() -> list[EvaluationResult]:
    return [evaluate_investigation(case, engine.investigate(case)) for case in corpus.list_cases()]


def model_adapter() -> OpenAIInvestigationAdapter:
    global _model_adapter
    if not live_model_settings.available:
        raise LiveModelUnavailable("Live model execution is disabled in this deployment")
    if _model_adapter is None:
        _model_adapter = OpenAIInvestigationAdapter(
            live_model_settings, redactor=persistence_redactor
        )
    return _model_adapter


def execute_private_model(input_chars: int, operation: Callable[[], T]) -> T:
    try:
        return model_gate.execute(input_chars, operation)
    except LiveModelUnavailable as exc:
        raise HTTPException(
            status_code=503, detail="Live model execution is disabled in this deployment"
        ) from exc
    except LiveModelLimitExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except LiveModelTimeout as exc:
        raise HTTPException(status_code=504, detail="The model provider timed out") from exc
    except (LiveModelProviderFailure, LiveModelOutputFailure) as exc:
        raise HTTPException(
            status_code=502, detail="The private model run could not produce a valid result"
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="Replay integrity verification failed") from exc


def run() -> None:
    uvicorn.run("escalation_lab.api:app", host="0.0.0.0", port=8000, reload=False)
