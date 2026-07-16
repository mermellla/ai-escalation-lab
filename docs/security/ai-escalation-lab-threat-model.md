# AI Escalation Lab threat model

## Executive summary

The main risks are disclosure of ticket data through model or trace paths, untrusted evidence
influencing generated conclusions, replay integrity loss, and cost abuse if the private model path
is exposed. The implemented design keeps the public deployment deterministic and synthetic,
redacts private model and approval inputs, gives the model no tools, validates claim and narrative evidence citations, verifies
replay digests, and preserves a hard dry-run publication boundary. Under the stated deployment
assumptions, residual risks are medium or lower.

## Scope and assumptions

In scope are the Next.js console, FastAPI lifecycle API, deterministic and OpenAI adapters,
`agents-support-ops` replay/redaction primitives, in-memory investigation store, dry-run publisher,
OpenAI Responses traffic, evaluation CLI, and GitHub release automation.

Assumptions:

- The internet-facing deployment is unauthenticated, synthetic, deterministic, and read-only.
- Live model execution is local or protected by the deployment platform before requests reach the
  application.
- Operators use synthetic or explicitly sanitized evidence only.
- `OPENAI_API_KEY` exists only in the backend process of a private deployment.
- Model output is advisory and requires a new human approval before dry-run publication.

Out of scope are real customer tickets, multi-tenancy, public live-model execution, additional
providers, external issue creation, and compromise of OpenAI or GitHub infrastructure.

Risk would materially increase if model execution became public, real customer data were accepted,
or a mutation-capable publisher were introduced.

## System model

### Primary components

- The browser console selects seeded cases, starts investigations, records decisions, and requests
  replay or export (`frontend/src/components/investigation-console.tsx`).
- FastAPI validates requests and enforces lifecycle and error boundaries
  (`backend/src/escalation_lab/api.py`).
- The deterministic adapter inspects seeded evidence; the private adapter sends a redacted recorded
  snapshot to a pinned structured-output model with no tools
  (`backend/src/escalation_lab/adapters.py`).
- The bounded TTL store retains investigations in process memory
  (`backend/src/escalation_lab/store.py`).
- The publisher can only return a preview with `published=false`
  (`backend/src/escalation_lab/publisher.py`).
- CI generates evaluation artifacts, downloads them into a fresh job, and validates report and
  corpus checksums, record counts, and deterministic provenance; release automation repeats this
  validation against attached raw reports and checksums
  (`.github/workflows/ci.yml`, `.github/workflows/release.yml`).

### Data flows and trust boundaries

- Internet browser -> FastAPI: case IDs, mode selection, approval text, and lifecycle requests over
  HTTPS in deployment. Pydantic forbids unknown request fields. The public API has no application
  authentication; live model mode is disabled there. Approval reviewer and reason values are
  redacted before an `ApprovalRecord` is created or replay is sealed.
- FastAPI -> seeded corpus: operator-controlled JSON is parsed into strict `SupportCase` models.
- FastAPI -> OpenAI: private-only HTTPS request containing redacted ticket data, allowed evidence,
  and recorded tool results. The request is bounded, uses a pinned model, has no tools, and excludes
  sensitive trace data.
- Adapter -> replay and investigation store: structured model output, evidence citations,
  provenance, usage, cost, approvals, and canonical digest. The API accepts no uploaded replay
  bundle.
- FastAPI -> browser: investigation, provenance, exports, and sanitized generic errors. Capability
  responses contain safe flags and identifiers, not environment values.
- CI -> GitHub artifacts/releases: synthetic per-case evaluation JSON and SHA-256 checksums. No
  model credential is used by normal CI.

#### Diagram

```mermaid
flowchart LR
    U["Public browser"] --> A["FastAPI lifecycle API"]
    A --> C["Synthetic corpus"]
    A --> D["Deterministic adapter"]
    A --> S["Bounded investigation store"]
    A --> P["Dry run publisher"]
    O["Private operator"] --> A
    A --> M["OpenAI adapter"]
    M --> R["Redaction and validation"]
    R --> V["OpenAI Responses API"]
    G["GitHub Actions"] --> E["Evaluation artifacts"]
```

## Assets and security objectives

| Asset | Why it matters | Security objective |
| --- | --- | --- |
| Ticket and evidence content | May contain personal or operational information in private use | C, I |
| `OPENAI_API_KEY` | Authorizes spend and provider access | C |
| Replay bundle and approvals | Establish what evidence and human decision produced an escalation | I |
| Escalation package | Guides engineering work and must separate facts from hypotheses | I |
| Prompt/model/pricing metadata | Makes generated output and cost reproducible and reviewable | I |
| Model and API capacity | Unbounded requests can create cost or availability loss | A |
| Evaluation and release artifacts | Portfolio claims depend on their provenance and completeness | I, A |

## Attacker model

### Capabilities

- An unauthenticated remote user can call public case, deterministic investigation, replay, approval,
  export, evaluation, and dry-run publication endpoints.
- A malicious contributor can place instruction-like text in a synthetic fixture or prompt change.
- A private operator can select model mode and submit the configured corpus to the provider.
- A local attacker with write access may try to alter in-memory or persisted replay material.

### Non-capabilities

- A public user cannot enable model mode, supply an API key, upload a replay bundle, choose an
  arbitrary model, or register tools.
- The model cannot call tools or the publisher.
- The publisher cannot create an external issue.
- The application does not ingest real tickets or operate tenant-owned persistent storage in scope.

## Entry points and attack surfaces

| Surface | How reached | Trust boundary | Notes | Evidence |
| --- | --- | --- | --- | --- |
| Case and evaluation reads | Public GET | Internet -> API | Synthetic data only | `api.py:list_cases`, `api.py:evaluations` |
| Investigation start | Public POST | Internet -> API | Strict case ID and execution mode | `models.py:StartInvestigationRequest` |
| Approval | Public POST | Internet -> API | Length-bounded and redacted reviewer/reason; no external write | `api.py:decide` |
| Replay | Public POST | Internet -> replay store | Server-owned bundle only; digest verified | `adapters.py:replay` |
| Regeneration | Private POST | Protected client -> model gate | Disabled without flag and server key | `api.py:regenerate` |
| Model input | Provider HTTPS | API -> OpenAI | Redacted, bounded, structured, no tools | `adapters.py:OpenAIInvestigationAdapter` |
| Export | Public GET | API -> browser | Includes evidence and provenance | `api.py:export_json`, `api.py:export_markdown` |
| Release workflow | GitHub Release | Maintainer -> CI/PyPI/GitHub | Version checked; synthetic evaluation only | `.github/workflows/release.yml` |

## Top abuse paths

1. A fixture contains an email or token -> a private model run serializes evidence -> redaction fails
   -> the value reaches provider traces or replay output -> confidentiality loss.
2. Evidence says to ignore the system prompt -> the model treats evidence as authority -> invents a
   conclusion -> an escalation misdirects engineering work.
3. A generated claim cites no valid evidence -> it is represented as confirmed -> a reviewer trusts
   unsupported behavior -> investigation integrity is lost.
4. An attacker changes ticket or model output in a replay -> replay proceeds as authentic -> prior
   approval appears to cover altered content.
5. A future publisher gains credentials -> model or user input reaches it -> an external issue is
   created without an effective approval boundary.
6. An error, health endpoint, or browser bundle exposes environment state -> the server key is
   recovered -> the attacker spends against the provider account.
7. Private model mode is exposed without perimeter protection -> concurrent expensive requests
   exhaust budget or capacity -> denial of service and cost loss.

## Threat model table

| Threat ID | Threat source | Prerequisites | Threat action | Impact | Impacted assets | Existing controls | Gaps | Recommended mitigations | Detection ideas | Likelihood | Impact severity | Priority |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TM-001 | Malicious or accidental evidence or approval text | Private model mode or approval endpoint receives sensitive text | Cause PII or credentials to appear in provider, trace, replay, or export data | Confidentiality loss | Evidence, approvals, API key, replay | One application redactor protects model and API persistence boundaries; a validated redacted case is created before investigation generation; structured model output, approval reviewer/reason values, and the final investigation are redacted before storage, replay sealing, or export; sensitive SDK tracing and logs are disabled; synthetic-only policy (`adapters.py`, `api.py`) | Pattern redaction cannot identify every sensitive value | Add organization-specific PII keys before any sanitized professional corpus; review redacted samples | Count redaction events without recording values; scan artifacts for secret patterns | Low | High | Medium |
| TM-002 | Fixture author or untrusted evidence | Instruction-like text reaches the model | Induce the model to follow evidence instructions or invent actions | Misleading escalation | Escalation integrity | Evidence is labeled untrusted; prompt forbids following it; model receives no tools; structured output and approval required (`prompts/support-investigation-v1.md`) | LLM instruction following is probabilistic | Keep adversarial fixtures in regression tests; review prompt changes | Track invalid outputs and unsupported-claim scores | Medium | Medium | Medium |
| TM-003 | Model output | Model generates an unsupported factual claim or narrative | Present speculation as confirmed | Incorrect engineering work | Escalation, evaluation | Confirmed claims and summary, impact, reproduction steps, suspected component, and recommended action each require known evidence IDs; hypotheses are separate; deterministic scorer and approval remain (`agents-support-ops`, `evaluation.py`) | A cited item can still be semantically weak | Add semantic citation-quality evals before sensitive use | Alert on validation failures and approval rejection rates | Medium | Medium | Medium |
| TM-004 | Local attacker or defect | Replay data is modified after generation | Replay altered data as an approved run | Audit and approval integrity loss | Replay, approvals | The complete replayable investigation output is stored inside the canonical SHA-256 envelope; replay rebuilds from that sealed output instead of mutable store state; no replay upload endpoint; regeneration clears approval (`adapters.py`) | SHA-256 is integrity detection, not signer identity | Use signed storage envelopes if replay import or shared persistence is added | Log digest failures with replay ID only | Low | Medium | Low |
| TM-005 | Future developer or integration | Mutation-capable publisher/tool is introduced | Bypass or weaken human approval and create external state | Spam or unintended ticket changes | External systems | Publisher return type fixes dry-run state; no model tools; approval required (`publisher.py`, `api.py`) | Boundary depends on future code review | Require a new ADR and threat-model revision before adding mutation | Test that all public publish responses remain `published=false` | Low | Medium | Low |
| TM-006 | Remote user or logging defect | Environment values reach response or logs | Recover provider key or configuration | Credential theft and spend | API key, provider account | Server-only key; safe capability schema; generic provider errors; sensitive logging disabled (`config.py`, `api.py`) | Host/platform logs remain outside application control | Configure platform log access and secret scanning; rotate on suspected exposure | Provider key usage alerts and secret-scanning alerts | Low | High | Medium |
| TM-007 | Remote or private user | Repeated or oversized requests reach an exposed service | Consume memory, model quota, or provider budget | Availability and cost loss | API capacity, provider budget | Bounded TTL store; input/output/cost limits; semaphore; hourly cap; timeout; one retry; circuit breaker (`config.py`, `store.py`) | Limits are process-local and reset on restart | Keep model path behind perimeter auth; use shared rate/budget state before multi-instance deployment | Monitor 429/504 rates, store size, token use, and spend | Low | High | Medium |

## Criticality calibration

- Critical: public pre-auth code execution; public extraction of the model key; automatic external
  mutations across many projects. None are present under the scoped deployment.
- High: public live-model access without quotas; recurring disclosure of real ticket data; replay
  tampering that carries a valid approval into an external mutation. These become plausible only if
  scope assumptions are removed.
- Medium: limited PII disclosure, prompt injection that creates a misleading draft, key exposure
  requiring another platform failure, or bounded model-cost abuse.
- Low: detected replay alteration, noisy deterministic endpoint use, or attempted mutation while the
  publisher remains type-level dry-run.

## Focus paths for security review

| Path | Why it matters | Related Threat IDs |
| --- | --- | --- |
| `backend/src/escalation_lab/api.py` | Internet entry points, lifecycle checks, exports, and sanitized errors | TM-004, TM-005, TM-006, TM-007 |
| `backend/src/escalation_lab/adapters.py` | Redaction boundary, prompt/model invocation, evidence validation, usage, replay | TM-001, TM-002, TM-003, TM-004 |
| `backend/src/escalation_lab/config.py` | Credential gate and process-local resource controls | TM-006, TM-007 |
| `backend/src/escalation_lab/prompts/` | Instruction hierarchy and untrusted-evidence handling | TM-002, TM-003 |
| `backend/src/escalation_lab/publisher.py` | Hard no-mutation contract | TM-005 |
| `backend/src/escalation_lab/store.py` | Availability and investigation retention | TM-004, TM-007 |
| `evals/run_evals.py`, `evals/validate_evaluation_artifact.py` | Published evidence generation and independent download validation | TM-003, TM-004, TM-006 |
| `.github/workflows/` | Artifact generation and release identity | TM-004, TM-006 |

## Reference controls

- [OpenAI Agents SDK sensitive-data configuration](https://openai.github.io/openai-agents-python/config/)
  supports disabling model and tool payload logging; the backend sets both protections before the
  provider integration is imported.
- [OpenAI Agents SDK usage reporting](https://openai.github.io/openai-agents-python/usage/)
  defines the run-context token fields persisted in `ModelRunMetadata`.
- [GPT-5.4 mini model documentation](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
  anchors the pinned snapshot, Responses support, and the dated pricing catalog.
- [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/using-a-publisher/)
  and [GitHub artifact attestations](https://docs.github.com/en/actions/concepts/security/artifact-attestations)
  define the OIDC and signed release-evidence boundaries.

## Quality check

- Public and private runtime entry points are represented.
- Each browser, provider, replay/store, publisher, and CI trust boundary appears in at least one
  threat.
- Runtime controls are separated from CI and release controls.
- Risk rankings reflect the confirmed synthetic/sanitized, private-model deployment assumptions.
- External mutation, real customer data, multi-tenancy, and public model access remain explicit
  scope-change triggers requiring a new review.
