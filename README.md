# AI Escalation Lab

AI Escalation Lab turns an incomplete customer report into an evidence-backed engineering escalation. It is a portfolio case study in support operations: traceability, failure handling, approval, replay, evaluation, and safe publication.

The seeded demo uses no model or API credential. That is intentional: a recruiter can reproduce every result, and the operational controls remain visible instead of disappearing behind model behavior.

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
- **Deterministic engine** is the public default. An optional model adapter can be added without changing the artifact formats.
- **Dry-run publisher** enforces a hard no-mutation boundary in the public demo.

## Run locally

Clone the package and its pinned operational dependency, then install both:

```powershell
git clone --recurse-submodules https://github.com/mermellla/ai-escalation-lab.git
cd ai-escalation-lab
python -m pip install -e ".\vendor\agents-support-ops[dev]"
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

## Deploy a read-only preview

Public preview: [ai-escalation-oorw85ukf-mermelllas-projects.vercel.app](https://ai-escalation-oorw85ukf-mermelllas-projects.vercel.app)

The repository includes a Vercel Services configuration that routes `/api/*` and `/health`
to FastAPI and all other paths to Next.js under one origin. Preview deployments use the
same seeded corpus and dry-run publisher as local development; no external mutation tool
is configured.

```powershell
npx vercel@latest deploy -y
```

## Evaluation result

The simple ticket-summary baseline scores **48.8%**. The evidence engine scores **83.3%**, a **34.5-point improvement**, across all 30 cases. The gate penalizes unsupported claims more heavily than incomplete evidence citation.

```powershell
python ai-escalation-lab/evals/run_evals.py --all
```

## Failure demonstration

The first case defaults to two injected evidence-tool timeouts. The executor retries with a fixed budget, succeeds on attempt three, records the attempts in the replay bundle, and exposes the closed circuit state. Tests separately cover retry exhaustion and circuit opening.

## Safety and privacy

- All cases and identities are synthetic.
- Secret-like strings, authorization values, email addresses, and configured PII keys are redacted before audit persistence.
- Confirmed claims fail validation unless they cite known evidence IDs.
- Model-generated replay output must be labeled; the seeded demo records `generated_model_output=false`.
- Publication remains blocked before approval and dry-run after approval.

## Repository map

- `backend/` — API, investigation engine, evaluation, tests.
- `frontend/` — recruiter-facing investigation console.
- `evals/` — 30 fixtures and the regression CLI.
- `docs/` — demo script, architecture decisions, and resume bullets.
- `vendor/agents-support-ops/` — pinned Git submodule for reproducible builds.
