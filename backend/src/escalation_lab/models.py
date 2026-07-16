from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from agents_support_ops import (
    ApprovalRecord,
    EscalationPackage,
    EvidenceItem,
    ModelRunMetadata,
    ReplayBundle,
    RunProvenance,
    TokenUsage,
)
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
    model_config = ConfigDict(extra="forbid")

    latency_ms: float
    retries: int
    token_usage: TokenUsage = Field(default_factory=TokenUsage)
    estimated_cost_usd: float
    circuit_status: Literal["closed", "open", "half-open"] = "closed"


class RecordedInvestigationOutput(BaseModel):
    """Complete result state stored inside the integrity-covered replay bundle."""

    model_config = ConfigDict(extra="forbid")

    evidence: list[EvidenceItem]
    investigation_steps: list[str]
    confirmed_claims: list[str]
    hypotheses: list[str]
    tool_runs: list[ToolRun]
    metrics: InvestigationMetrics
    escalation_decision: Literal["escalate", "do_not_escalate"]
    escalation: EscalationPackage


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
    escalation_decision: Literal["escalate", "do_not_escalate"]
    escalation: EscalationPackage
    replay: ReplayBundle
    provenance: RunProvenance = Field(default_factory=RunProvenance)
    model_run: ModelRunMetadata | None = None
    approval: ApprovalRecord | None = None


class StartInvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    simulate_failure: bool = False
    mode: Literal["deterministic", "model"] = "deterministic"


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    reviewer: str = Field(min_length=2, max_length=80)
    reason: str = Field(min_length=3, max_length=500)


class PublishResult(BaseModel):
    mode: Literal["dry-run"] = "dry-run"
    published: Literal[False] = False
    target: str
    preview: str
    message: str


class ModelCapability(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    provider: Literal["openai"] = "openai"
    model: str
    prompt_id: str
    prompt_version: str


class Capabilities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_modes: list[Literal["deterministic", "model"]]
    public_default: Literal["deterministic"] = "deterministic"
    deterministic_evaluation: Literal[True] = True
    external_mutations: Literal[False] = False
    live_model: ModelCapability


class InvestigationDraft(BaseModel):
    """Structured model output before evidence-linked escalation validation."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=2000)
    impact: str = Field(min_length=1, max_length=2000)
    investigation_steps: list[str] = Field(min_length=1, max_length=20)
    reproduction_steps: list[str] = Field(min_length=1, max_length=20)
    suspected_component: str = Field(min_length=1, max_length=200)
    recommended_next_action: str = Field(min_length=1, max_length=2000)
    confirmed_claims: list[str] = Field(default_factory=list, max_length=20)
    hypotheses: list[str] = Field(default_factory=list, max_length=20)
    claim_evidence: dict[str, list[str]] = Field(default_factory=dict)
    narrative_evidence: dict[str, list[str]]
    escalation_decision: Literal["escalate", "do_not_escalate"]


class EvaluationResult(BaseModel):
    case_id: str
    evidence_coverage: float
    investigation_completeness: float
    unsupported_claim_score: float
    expected_escalation_decision: Literal["escalate", "do_not_escalate"]
    actual_escalation_decision: Literal["escalate", "do_not_escalate"]
    escalation_decision_score: float
    total_score: float
    passed: bool
    findings: list[str]
