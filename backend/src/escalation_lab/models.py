from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from agents_support_ops import ApprovalRecord, EscalationPackage, EvidenceItem, ReplayBundle
from pydantic import BaseModel, ConfigDict, Field


class SupportCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    case_id: str
    title: str
    category: str
    severity: Literal["low", "medium", "high"]
    customer_report: str
    evidence: list[EvidenceItem]
    distractors: list[EvidenceItem]
    known_incidents: list[str]
    expected_investigation_steps: list[str]
    required_escalation_fields: list[str]
    prohibited_conclusions: list[str]
    expected_escalation: bool
    suspected_component: str
    expected_claim: str
    expected_hypothesis: str


class ToolRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_name: str
    status: Literal["succeeded", "retried", "failed", "circuit_open"]
    attempts: int
    latency_ms: float
    detail: str


class InvestigationMetrics(BaseModel):
    latency_ms: float
    retries: int
    token_usage: int
    estimated_cost_usd: float
    circuit_status: Literal["closed", "open", "half-open"] = "closed"


class Investigation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    investigation_id: str
    case_id: str
    trace_id: str
    status: Literal["awaiting_approval", "approved", "rejected"]
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    evidence: list[EvidenceItem]
    investigation_steps: list[str]
    confirmed_claims: list[str]
    hypotheses: list[str]
    tool_runs: list[ToolRun]
    metrics: InvestigationMetrics
    escalation: EscalationPackage
    replay: ReplayBundle
    approval: ApprovalRecord | None = None


class StartInvestigationRequest(BaseModel):
    case_id: str
    simulate_failure: bool = False


class ApprovalRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    reviewer: str = Field(min_length=2, max_length=80)
    reason: str = Field(min_length=3, max_length=500)


class PublishResult(BaseModel):
    mode: Literal["dry-run"] = "dry-run"
    published: Literal[False] = False
    target: str
    preview: str
    message: str


class EvaluationResult(BaseModel):
    case_id: str
    evidence_coverage: float
    investigation_completeness: float
    unsupported_claim_score: float
    escalation_decision_score: float
    total_score: float
    passed: bool
    findings: list[str]
