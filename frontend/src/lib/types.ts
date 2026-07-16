export type EvidenceItem = {
  evidence_id: string;
  source: string;
  title: string;
  content: string;
  observed_at: string | null;
};

export type SupportCase = {
  schema_version: "1.0";
  case_id: string;
  title: string;
  category: string;
  severity: "low" | "medium" | "high";
  customer_report: string;
  evidence: EvidenceItem[];
  distractors: EvidenceItem[];
  known_incidents: string[];
  expected_investigation_steps: string[];
  required_escalation_fields: string[];
  prohibited_conclusions: string[];
  expected_escalation: boolean;
  suspected_component: string;
  expected_claim: string;
  expected_hypothesis: string;
};

export type ApprovalRecord = {
  decision: "approved" | "rejected";
  reviewer: string;
  reason: string;
  decided_at: string;
};

export type TokenUsage = {
  request_count: number;
  input_tokens: number;
  cached_input_tokens: number;
  output_tokens: number;
  reasoning_output_tokens: number;
  total_tokens: number;
};

export type RunProvenance = {
  execution_mode: "deterministic" | "model";
  tool_results: "executed" | "recorded";
  evaluation: "deterministic";
  model_output: "not_used" | "newly_generated" | "recorded" | "regenerated";
  parent_replay_id: string | null;
};

export type ModelRunMetadata = {
  provider: "openai";
  model: string;
  prompt_id: string;
  prompt_version: string;
  prompt_sha256: string;
  generated_at: string;
  usage: TokenUsage;
  estimated_cost_usd: number;
  pricing_catalog_version: string;
};

export type Capabilities = {
  execution_modes: Array<"deterministic" | "model">;
  public_default: "deterministic";
  deterministic_evaluation: true;
  external_mutations: false;
  live_model: {
    enabled: boolean;
    provider: "openai";
    model: string;
    prompt_id: string;
    prompt_version: string;
  };
};

export type Investigation = {
  investigation_id: string;
  case_id: string;
  trace_id: string;
  status: "awaiting_approval" | "approved" | "rejected";
  started_at: string;
  evidence: EvidenceItem[];
  investigation_steps: string[];
  confirmed_claims: string[];
  hypotheses: string[];
  tool_runs: Array<{
    tool_name: string;
    status: "succeeded" | "retried" | "failed" | "circuit_open";
    attempts: number;
    latency_ms: number;
    detail: string;
  }>;
  metrics: {
    latency_ms: number;
    retries: number;
    token_usage: TokenUsage;
    estimated_cost_usd: number;
    circuit_status: "closed" | "open" | "half-open";
  };
  escalation_decision: "escalate" | "do_not_escalate";
  escalation: {
    escalation_id: string;
    summary: string;
    impact: string;
    suspected_component: string;
    recommended_next_action: string;
    claim_evidence: Record<string, string[]>;
    narrative_evidence: Record<
      | "summary"
      | "impact"
      | "reproduction_steps"
      | "suspected_component"
      | "recommended_next_action",
      string[]
    >;
  };
  replay: {
    replay_id: string;
    generated_model_output: boolean;
    provenance: RunProvenance;
    model_run: ModelRunMetadata | null;
    tool_exchanges: Array<{
      attempt: number;
      result_provenance: "executed" | "recorded";
    }>;
  };
  provenance: RunProvenance;
  model_run: ModelRunMetadata | null;
  approval: ApprovalRecord | null;
};

export type EvaluationResult = {
  case_id: string;
  expected_escalation_decision: "escalate" | "do_not_escalate";
  actual_escalation_decision: "escalate" | "do_not_escalate";
  escalation_decision_score: number;
  total_score: number;
  passed: boolean;
};
