# ADR 001: Deterministic public demo

## Status

Accepted.

## Context

A portfolio reviewer should be able to reproduce the system without an API key. A model-only demo would make evaluation results, cost, and failure behavior depend on credentials and current provider behavior.

## Decision

Use a deterministic evidence engine for seeded cases and CI evaluation. Keep it as the public
default even after adding the optional credential-gated OpenAI adapter. Every artifact records
whether tool results were executed or replayed and whether model output was newly generated,
recorded, or regenerated.

The deterministic decision rule escalates medium/high cases only when the fixture contains
observed system evidence. Low-severity fixtures represent documented support resolutions. The
evaluation compares this actual typed decision with the expected fixture decision; it never copies
the expected label into the result.

## Consequences

The public workflow remains reproducible and inexpensive. Private runs can demonstrate a real
model without changing the deterministic evaluation contract or granting the model tools.
