# ADR 002: Hard no-mutation demo boundary

## Status

Accepted.

## Decision

The publisher implements preview-only behavior. Approval is still required to exercise the lifecycle, but the publisher's return type fixes `published` to `false` and `mode` to `dry-run`.

## Consequences

The demo proves approval and artifact preparation without risking spam, accidental issue creation, or credential exposure.
