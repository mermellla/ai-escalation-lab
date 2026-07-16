from __future__ import annotations

from agents_support_ops import EscalationPackage

from .models import PublishResult


class DryRunIssuePublisher:
    def publish(self, escalation: EscalationPackage, target: str = "engineering") -> PublishResult:
        return PublishResult(
            target=target,
            preview=escalation.to_markdown(),
            message="Demo mode is read-only. No external issue was created.",
        )
