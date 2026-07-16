# ADR 003: Private model execution boundary

## Status

Accepted.

## Context

A real model path makes the adapter, usage accounting, and prompt provenance inspectable. An
unauthenticated public model endpoint would create credential, denial-of-service, and cost risk.

## Decision

Support one server-configured OpenAI model snapshot in local or access-protected deployments.
The adapter receives redacted recorded evidence, exposes no tools, produces structured output,
and requires known evidence citations for confirmed claims and every factual narrative field.
Approval reviewer/reason input uses the same application redactor before storage or replay sealing.
Public
deployments keep `ENABLE_LIVE_MODEL=false` and do not receive `OPENAI_API_KEY`.

Recorded replay never calls the provider. Regeneration is a separate action that creates a new
trace and replay, records model and prompt versions, and clears any previous approval.

## Consequences

Reviewers can inspect real usage and cost metadata without making the portfolio demo dependent on
credentials. Enabling the adapter outside a protected environment remains an unsupported and
high-risk deployment choice.
