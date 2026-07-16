# AI Escalation Lab

AI Escalation Lab turns an incomplete customer report into an evidence-backed engineering escalation. It is a portfolio case study in support operations: traceability, failure handling, approval, replay, evaluation, and safe publication.

The seeded public demo uses no model or API credential. That is intentional: a recruiter can
reproduce every result, and the operational controls remain visible instead of disappearing
behind model behavior. A separate private adapter demonstrates a real OpenAI model with explicit
prompt, model, token, cost, and replay provenance.

## Demonstrated workflow

```mermaid
flowchart LR
    T[Customer ticket] --> E[Evidence inspection]
    E --> I[Investigation]
    I --> A{Human approval}
    A -->|reject| R[Recorded rejection]
    A -->|approve| P[Escalation package]
    P --> D[Dry-run publisher]
    I --> X[Trace and replay bundle]
    X --> V[Regression evaluation]
```

The console exposes trace IDs, tool attempts, retry count, circuit state, latency, token usage, estimated cost, evidence citations, approval state, replay provenance, and Markdown/JSON exports.

## Architecture

- **FastAPI** validates 30 versioned synthetic fixtures and serves the investigation lifecycle.
- **agents-support-ops** supplies evidence-linked models, audit redaction, retry/circuit policies, replay, and trace normalization.
- **Next.js 16 / React 19** provides the responsive investigation console.
- **Deterministic adapter** remains the public and CI default.
- **OpenAI adapter** optionally runs the pinned `gpt-5.4-mini-2026-03-17` snapshot against a redacted recorded evidence bundle. It receives no tools.
- **Dry-run publisher** enforces a hard no-mutation boundary in the public demo.

## Run locally

Install the published operational package and the credential-free backend:

```powershell
git clone https://github.com/mermellla/ai-escalation-lab.git
cd ai-escalation-lab
python -m pip install agents-support-ops==0.2.0
python -m pip install -e ".\backend[dev]"
uvicorn escalation_lab.api:app --port 8000
```

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000`.

## Run the private model adapter

Use synthetic or explicitly sanitized cases only. Install the optional model dependency and keep
the key in the backend environment; never put it in a `NEXT_PUBLIC_` variable or browser storage.

```powershell
python -m pip install -e ".\backend[dev,model]"
$env:ENABLE_LIVE_MODEL="true"
$env:OPENAI_API_KEY="<server-side key>"
uvicorn escalation_lab.api:app --port 8000
```

The default limits allow one concurrent request, 20 requests per process-hour, 32,768 input
characters, 2,000 output tokens, a 30-second timeout, one retry, and a $0.05 estimated per-run
ceiling. Recorded replay is offline. “Regenerate model output” is the only action that makes a new
provider request, and it clears the earlier approval.

## Deploy a read-only preview

Public demo: [ai-escalation-lab.vercel.app](https://ai-escalation-lab.vercel.app)

The repository includes a Vercel Services configuration that routes `/api/*` and `/health`
to FastAPI and all other paths to Next.js under one origin. Preview deployments use the
same seeded corpus and dry-run publisher as local development. Keep `ENABLE_LIVE_MODEL=false`, do
not configure `OPENAI_API_KEY`, and do not configure an external mutation tool.

```powershell
npx vercel@latest deploy -y
```

## Evaluation result

The simple always-escalate baseline scores **53.8%**. The evidence engine scores **100.0%**, a
**46.2-point improvement**, across 20 escalation and 10 evidence-backed non-escalation cases. The
gate compares the actual typed escalation decision with the fixture expectation and penalizes
unsupported claims more heavily than incomplete evidence citation.

```powershell
python .\evals\run_evals.py --all
python .\evals\run_evals.py --all --output .\output\evaluation-report.json
```

CI retains the raw schema `1.1` per-case report and checksum for 90 days. A separate job downloads
the uploaded artifact into a clean directory and verifies its checksum, corpus digest,
credential-free provenance, and all 30 baseline/current records. GitHub Releases attach
the same files, including all baseline and current results rather than only the aggregate score.

## Failure demonstration

The first case defaults to two injected evidence-tool timeouts. The executor retries with a fixed budget, succeeds on attempt three, records the attempts in the replay bundle, and exposes the closed circuit state. Tests separately cover retry exhaustion and circuit opening.

## Safety and privacy

- All cases and identities are synthetic.
- Secret-like strings, authorization values, email addresses, configured PII keys, and approval reviewer/reason values are redacted before provider calls, investigation storage, replay persistence, and export.
- Confirmed claims and every factual escalation narrative field fail validation unless they cite known evidence IDs.
- The model receives redacted evidence and recorded tool results, with sensitive SDK trace and log payloads disabled.
- Replay schema `1.1` records the complete replayable investigation output alongside execution, tool, model snapshot, prompt version/hash, token usage, and cost; canonical integrity covers all of it.
- Recorded replay never calls a tool or provider; explicit regeneration creates a new trace and requires a new approval.
- Publication remains blocked before approval and dry-run after approval.
- The [threat model](docs/security/ai-escalation-lab-threat-model.md) documents prompt injection, PII, tampering, mutation, environment, and cost boundaries.

## Repository map

- `backend/` — API, investigation engine, evaluation, tests.
- `frontend/` — recruiter-facing investigation console.
- `evals/` — 30 fixtures and the regression CLI.
- `docs/` — demo script, architecture decisions, and resume bullets.
- `agents-support-ops` — separately published, provenance-attested companion dependency.
