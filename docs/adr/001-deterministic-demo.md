# ADR 001: Deterministic public demo

## Status

Accepted.

## Context

A portfolio reviewer should be able to reproduce the system without an API key. A model-only demo would make evaluation results, cost, and failure behavior depend on credentials and current provider behavior.

## Decision

Use a deterministic evidence engine for seeded cases. Keep artifact schemas and operational adapters model-neutral. Mark whether replay regenerates model output.

## Consequences

The public workflow is reproducible and inexpensive. It demonstrates operational architecture rather than model quality. A live model adapter remains future work and must pass the same evaluation contract.
