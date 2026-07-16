"""Backward-compatible deterministic engine import."""

from .adapters import DeterministicInvestigationAdapter


class InvestigationEngine(DeterministicInvestigationAdapter):
    """Compatibility name for the deterministic public adapter."""
