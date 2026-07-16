"use client";

import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  CircleDot,
  ClipboardCheck,
  Clock3,
  Code2,
  FileDown,
  FileSearch,
  GitBranch,
  Play,
  RefreshCcw,
  RotateCcw,
  Search,
  ShieldCheck,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { api } from "@/lib/api";
import type { Capabilities, EvaluationResult, Investigation, SupportCase } from "@/lib/types";

const stages = [
  "Ticket intake",
  "Evidence inspection",
  "Agent investigation",
  "Human approval",
  "Escalation package",
  "Trace review",
];

function statusLabel(status: Investigation["status"]) {
  if (status === "awaiting_approval") return "Awaiting review";
  return status === "approved" ? "Approved" : "Rejected";
}

export function InvestigationConsole() {
  const [cases, setCases] = useState<SupportCase[]>([]);
  const [evaluations, setEvaluations] = useState<EvaluationResult[]>([]);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [selectedId, setSelectedId] = useState("case-001");
  const [category, setCategory] = useState("all");
  const [query, setQuery] = useState("");
  const [simulateFailure, setSimulateFailure] = useState(true);
  const [executionMode, setExecutionMode] = useState<"deterministic" | "model">(
    "deterministic",
  );
  const [investigation, setInvestigation] = useState<Investigation | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reviewer, setReviewer] = useState("Portfolio reviewer");
  const [reason, setReason] = useState("Evidence and reproduction steps are complete.");

  useEffect(() => {
    Promise.all([api.cases(), api.evaluations(), api.capabilities()])
      .then(([caseData, evaluationData, capabilityData]) => {
        setCases(caseData);
        setEvaluations(evaluationData);
        setCapabilities(capabilityData);
      })
      .catch((caught: unknown) =>
        setError(caught instanceof Error ? caught.message : "The demo API is unavailable."),
      )
      .finally(() => setLoading(false));
  }, []);

  const selectedCase = cases.find((item) => item.case_id === selectedId) ?? cases[0];
  const categories = useMemo(
    () => ["all", ...Array.from(new Set(cases.map((item) => item.category)))],
    [cases],
  );
  const filtered = cases.filter((item) => {
    const matchesCategory = category === "all" || item.category === category;
    const haystack = `${item.title} ${item.customer_report} ${item.case_id}`.toLowerCase();
    return matchesCategory && haystack.includes(query.toLowerCase());
  });
  const evaluation = evaluations.find((item) => item.case_id === selectedId);

  async function runInvestigation() {
    if (!selectedCase) return;
    setRunning(true);
    setError(null);
    setNotice(null);
    try {
      setInvestigation(
        await api.investigate(selectedCase.case_id, simulateFailure, executionMode),
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The investigation could not start.");
    } finally {
      setRunning(false);
    }
  }

  async function decide(decision: "approved" | "rejected") {
    if (!investigation) return;
    setRunning(true);
    setError(null);
    try {
      setInvestigation(
        await api.approve(investigation.investigation_id, decision, reviewer, reason),
      );
      setNotice(decision === "approved" ? "Approval recorded." : "Rejection recorded.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The decision could not be saved.");
    } finally {
      setRunning(false);
    }
  }

  async function replay() {
    if (!investigation) return;
    setRunning(true);
    setError(null);
    try {
      setInvestigation(await api.replay(investigation.investigation_id));
      setNotice("Recorded tool results replayed without live access.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Replay failed.");
    } finally {
      setRunning(false);
    }
  }

  async function regenerate() {
    if (!investigation) return;
    setRunning(true);
    setError(null);
    try {
      setInvestigation(await api.regenerate(investigation.investigation_id));
      setNotice("A new model output was generated from the recorded evidence. Review it again.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Model regeneration failed.");
    } finally {
      setRunning(false);
    }
  }

  async function dryRunPublish() {
    if (!investigation) return;
    setRunning(true);
    setError(null);
    try {
      const result = await api.publish(investigation.investigation_id);
      setNotice(result.message);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Dry run failed.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-lockup">
          <div className="brand-mark" aria-hidden="true"><GitBranch size={20} /></div>
          <div>
            <p className="product-name">AI Escalation Lab</p>
            <p className="product-purpose">Evidence-first support investigations</p>
          </div>
        </div>
        <div className="topbar-actions">
          <span className="demo-state"><ShieldCheck size={16} /> Read-only demo</span>
          <a href="http://localhost:8000/docs" target="_blank" rel="noreferrer" className="text-link">
            API docs <ArrowRight size={15} />
          </a>
        </div>
      </header>

      <div className="workspace">
        <aside className="case-rail" aria-label="Support cases">
          <div className="rail-heading">
            <div>
              <h1>Investigation queue</h1>
              <p>{cases.length || 30} synthetic cases</p>
            </div>
            <span className="corpus-version">v1.0</span>
          </div>
          <label className="search-field">
            <Search size={17} aria-hidden="true" />
            <span className="sr-only">Search cases</span>
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search cases"
            />
          </label>
          <label className="select-field">
            <span className="sr-only">Filter by category</span>
            <select value={category} onChange={(event) => setCategory(event.target.value)}>
              {categories.map((item) => <option key={item} value={item}>{item === "all" ? "All categories" : item}</option>)}
            </select>
            <ChevronDown size={16} aria-hidden="true" />
          </label>
          <div className="case-list" aria-busy={loading}>
            {loading && Array.from({ length: 6 }, (_, index) => <div className="case-skeleton" key={index} />)}
            {!loading && filtered.map((item) => (
              <button
                className={`case-row ${item.case_id === selectedId ? "selected" : ""}`}
                key={item.case_id}
                onClick={() => {
                  setSelectedId(item.case_id);
                  setInvestigation(null);
                  setNotice(null);
                }}
              >
                <span className={`severity-dot ${item.severity}`} aria-label={`${item.severity} severity`} />
                <span className="case-copy">
                  <span className="case-title">{item.customer_report}</span>
                  <span className="case-meta">{item.case_id} · {item.category}</span>
                </span>
                {evaluations.find((result) => result.case_id === item.case_id)?.passed && (
                  <Check size={15} className="passed-icon" aria-label="Regression passed" />
                )}
              </button>
            ))}
            {!loading && filtered.length === 0 && (
              <p className="empty-list">No cases match these filters.</p>
            )}
          </div>
        </aside>

        <main className="case-workspace">
          {error && (
            <div className="inline-message error" role="alert">
              <AlertTriangle size={18} />
              <span>{error} {error.includes("fetch") && "Start the FastAPI service on port 8000."}</span>
              <button onClick={() => setError(null)} aria-label="Dismiss error"><X size={17} /></button>
            </div>
          )}
          {notice && (
            <div className="inline-message success" role="status">
              <CheckCircle2 size={18} /><span>{notice}</span>
              <button onClick={() => setNotice(null)} aria-label="Dismiss message"><X size={17} /></button>
            </div>
          )}

          {selectedCase ? (
            <>
              <section className="case-header">
                <div className="case-heading-copy">
                  <div className="case-identifiers">
                    <span>{selectedCase.case_id}</span>
                    <span className={`severity-label ${selectedCase.severity}`}>{selectedCase.severity}</span>
                    <span>{selectedCase.category}</span>
                  </div>
                  <h2>{selectedCase.customer_report}</h2>
                  <p>Seeded evidence is visible before analysis. Conclusions must cite an item below or remain a hypothesis.</p>
                </div>
                <div className="run-controls">
                  <label className="mode-control">
                    <span>Run mode</span>
                    <select
                      value={executionMode}
                      onChange={(event) =>
                        setExecutionMode(event.target.value as "deterministic" | "model")
                      }
                    >
                      <option value="deterministic">Deterministic</option>
                      <option value="model" disabled={!capabilities?.live_model.enabled}>
                        OpenAI model {capabilities?.live_model.enabled ? "" : "(private only)"}
                      </option>
                    </select>
                  </label>
                  <label className="check-control">
                    <input
                      type="checkbox"
                      checked={simulateFailure}
                      onChange={(event) => setSimulateFailure(event.target.checked)}
                    />
                    Simulate two tool timeouts
                  </label>
                  <button className="primary-button" onClick={runInvestigation} disabled={running}>
                    {running ? <RefreshCcw size={17} className="spin" /> : <Play size={17} fill="currentColor" />}
                    {investigation ? "Run again" : "Start investigation"}
                  </button>
                </div>
              </section>

              <nav className="stage-track" aria-label="Investigation stages">
                {stages.map((stage, index) => {
                  const complete = Boolean(
                    investigation && (index < 3 || index > 3 || investigation.status !== "awaiting_approval"),
                  );
                  const current = investigation ? index === 3 && investigation.status === "awaiting_approval" : index === 0;
                  return (
                    <div className={`stage ${complete ? "complete" : ""} ${current ? "current" : ""}`} key={stage}>
                      <span className="stage-marker">{complete ? <Check size={14} /> : index + 1}</span>
                      <span>{stage}</span>
                    </div>
                  );
                })}
              </nav>

              <div className="detail-layout">
                <div className="evidence-column">
                  <section className="section-block">
                    <div className="section-heading">
                      <div><h3>Allowed evidence</h3><p>Only these items may support confirmed claims.</p></div>
                      <span className="count-label">{selectedCase.evidence.length} items</span>
                    </div>
                    <div className="evidence-list">
                      {selectedCase.evidence.map((item) => (
                        <article className="evidence-row" key={item.evidence_id}>
                          <span className="source-icon" aria-hidden="true">
                            {item.source === "service_log" ? <Code2 size={17} /> : <FileSearch size={17} />}
                          </span>
                          <div>
                            <div className="evidence-meta"><code>{item.evidence_id}</code><span>{item.source.replaceAll("_", " ")}</span></div>
                            <h4>{item.title}</h4>
                            <p>{item.content}</p>
                          </div>
                        </article>
                      ))}
                    </div>
                  </section>

                  <section className="section-block quiet-block">
                    <div className="section-heading">
                      <div><h3>Distractor evidence</h3><p>Present in the case, but unrelated to the reported behavior.</p></div>
                    </div>
                    {selectedCase.distractors.map((item) => (
                      <p className="distractor" key={item.evidence_id}><CircleDot size={15} /> {item.content}</p>
                    ))}
                  </section>

                  {investigation && (
                    <section className="section-block">
                      <div className="section-heading">
                        <div><h3>Investigation result</h3><p>Facts and hypotheses remain visually distinct.</p></div>
                        <span className={`status-badge ${investigation.status}`}>{statusLabel(investigation.status)}</span>
                      </div>
                      <div className="finding-group confirmed">
                        <h4><CheckCircle2 size={17} /> Confirmed</h4>
                        {investigation.confirmed_claims.map((claim) => (
                          <div className="claim" key={claim}>
                            <p>{claim}</p>
                            <span>{investigation.escalation.claim_evidence[claim]?.join(", ")}</span>
                          </div>
                        ))}
                      </div>
                      <div className="finding-group hypothesis">
                        <h4><AlertTriangle size={17} /> Hypothesis</h4>
                        {investigation.hypotheses.map((item) => <p key={item}>{item}</p>)}
                      </div>
                    </section>
                  )}
                </div>

                <aside className="operations-column" aria-label="Investigation operations">
                  <section className="ops-section">
                    <h3>Regression gate</h3>
                    <div className="score-line">
                      <span>{evaluation?.passed ? <CheckCircle2 size={18} /> : <Clock3 size={18} />}</span>
                      <div><strong>{evaluation ? `${Math.round(evaluation.total_score * 100)}%` : "Pending"}</strong><small>{evaluation?.passed ? "Seeded case passed" : "Loading evaluation"}</small></div>
                    </div>
                    <p className="ops-note">Score combines evidence coverage, investigation completeness, unsupported claims, and escalation choice.</p>
                  </section>

                  {investigation ? (
                    <>
                      <section className="ops-section">
                        <div className="ops-heading"><h3>Operational trace</h3><Activity size={17} /></div>
                        <dl className="metric-list">
                          <div><dt>Trace</dt><dd title={investigation.trace_id}>{investigation.trace_id.slice(0, 18)}…</dd></div>
                          <div><dt>Latency</dt><dd>{investigation.metrics.latency_ms.toFixed(1)} ms</dd></div>
                          <div><dt>Retries</dt><dd>{investigation.metrics.retries}</dd></div>
                          <div><dt>Circuit</dt><dd>{investigation.metrics.circuit_status}</dd></div>
                           <div><dt>Tokens</dt><dd>{investigation.metrics.token_usage.total_tokens}</dd></div>
                           <div><dt>Cost</dt><dd>${investigation.metrics.estimated_cost_usd.toFixed(6)}</dd></div>
                        </dl>
                        <div className="tool-event">
                          <span className={investigation.tool_runs[0].status === "retried" ? "event-warning" : "event-success"} />
                          <div><code>{investigation.tool_runs[0].tool_name}</code><p>{investigation.tool_runs[0].attempts} attempts · {investigation.tool_runs[0].detail}</p></div>
                        </div>
                      </section>

                      <section className="ops-section provenance-section">
                        <div className="ops-heading"><h3>Run provenance</h3><GitBranch size={17} /></div>
                        <dl className="metric-list">
                          <div><dt>Execution</dt><dd>{investigation.provenance.execution_mode}</dd></div>
                          <div><dt>Tool results</dt><dd>{investigation.provenance.tool_results}</dd></div>
                          <div><dt>Evaluation</dt><dd>{investigation.provenance.evaluation}</dd></div>
                          <div><dt>Model output</dt><dd>{investigation.provenance.model_output.replaceAll("_", " ")}</dd></div>
                          <div><dt>Model</dt><dd title={investigation.model_run?.model}>{investigation.model_run ? `${investigation.model_run.provider}/${investigation.model_run.model}` : "not used"}</dd></div>
                          <div><dt>Prompt</dt><dd>{investigation.model_run ? `${investigation.model_run.prompt_id}@${investigation.model_run.prompt_version}` : "not used"}</dd></div>
                          {investigation.model_run && (
                            <>
                              <div><dt>Prompt hash</dt><dd>{investigation.model_run.prompt_sha256.slice(0, 12)}</dd></div>
                              <div><dt>Input tokens</dt><dd>{investigation.model_run.usage.input_tokens}</dd></div>
                              <div><dt>Cached input</dt><dd>{investigation.model_run.usage.cached_input_tokens}</dd></div>
                              <div><dt>Output tokens</dt><dd>{investigation.model_run.usage.output_tokens}</dd></div>
                              <div><dt>Reasoning tokens</dt><dd>{investigation.model_run.usage.reasoning_output_tokens}</dd></div>
                              <div><dt>Pricing</dt><dd>{investigation.model_run.pricing_catalog_version}</dd></div>
                            </>
                          )}
                        </dl>
                        <p className="ops-note">Evaluation remains deterministic even when the investigation output is newly generated.</p>
                      </section>

                      <section className="ops-section approval-section">
                        <div className="ops-heading"><h3>Human decision</h3><ClipboardCheck size={17} /></div>
                        {investigation.status === "awaiting_approval" ? (
                          <div className="approval-form">
                            <label>Reviewer<input value={reviewer} onChange={(event) => setReviewer(event.target.value)} /></label>
                            <label>Decision note<textarea value={reason} onChange={(event) => setReason(event.target.value)} rows={3} /></label>
                            <div className="decision-actions">
                              <button className="secondary-button danger-action" onClick={() => decide("rejected")} disabled={running}><X size={16} />Reject</button>
                              <button className="primary-button" onClick={() => decide("approved")} disabled={running}><Check size={16} />Approve</button>
                            </div>
                          </div>
                        ) : (
                          <div className={`decision-record ${investigation.status}`}>
                            {investigation.status === "approved" ? <CheckCircle2 size={19} /> : <X size={19} />}
                            <div><strong>{statusLabel(investigation.status)}</strong><p>{investigation.approval?.reason}</p></div>
                          </div>
                        )}
                      </section>

                      <section className="ops-section">
                        <h3>Escalation package</h3>
                        <p className="ops-note">
                          Decision: {investigation.escalation_decision.replaceAll("_", " ")}
                        </p>
                        <p className="ops-note">{investigation.escalation.recommended_next_action}</p>
                        <p className="ops-note">
                          Evidence: {investigation.escalation.narrative_evidence.recommended_next_action.join(", ")}
                        </p>
                        <div className="stacked-actions">
                          <a className="secondary-button" href={api.exportUrl(investigation.investigation_id, "md")} target="_blank"><FileDown size={16} />Markdown</a>
                          <a className="secondary-button" href={api.exportUrl(investigation.investigation_id, "json")} target="_blank"><FileDown size={16} />JSON</a>
                          <button className="secondary-button" onClick={replay} disabled={running}><RotateCcw size={16} />Replay recorded run</button>
                          {investigation.model_run && (
                            <button
                              className="secondary-button"
                              onClick={regenerate}
                              disabled={running || !capabilities?.live_model.enabled}
                              title={capabilities?.live_model.enabled ? "Generate a new model output" : "Available only in a protected model-enabled deployment"}
                            >
                              <RefreshCcw size={16} />Regenerate model output
                            </button>
                          )}
                          <button className="secondary-button" onClick={dryRunPublish} disabled={running || investigation.status !== "approved"}><ShieldCheck size={16} />Dry-run publish</button>
                        </div>
                        <p className="safety-note"><ShieldCheck size={14} />External mutation is disabled.</p>
                      </section>
                    </>
                  ) : (
                    <section className="ops-section first-run">
                      <FileSearch size={24} />
                      <h3>Ready to investigate</h3>
                      <p>Start the seeded run to inspect retries, evidence citations, approval, replay, and export.</p>
                    </section>
                  )}
                </aside>
              </div>
            </>
          ) : !loading && (
            <div className="empty-workspace"><FileSearch size={30} /><h2>No case selected</h2><p>Choose a case from the investigation queue.</p></div>
          )}
        </main>
      </div>
    </div>
  );
}
