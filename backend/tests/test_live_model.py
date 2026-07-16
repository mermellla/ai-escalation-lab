import os

import pytest

from escalation_lab.adapters import OpenAIInvestigationAdapter
from escalation_lab.api import corpus
from escalation_lab.config import LiveModelSettings


@pytest.mark.live_model
@pytest.mark.skipif(not os.getenv("OPENAI_API_KEY"), reason="OPENAI_API_KEY is not configured")
def test_one_private_seeded_case_with_openai() -> None:
    adapter = OpenAIInvestigationAdapter(
        LiveModelSettings(enabled=True, api_key=os.environ["OPENAI_API_KEY"])
    )

    investigation = adapter.investigate(corpus.get("case-001"))

    assert investigation.model_run is not None
    assert investigation.model_run.usage.total_tokens > 0
    assert investigation.model_run.estimated_cost_usd > 0
    assert investigation.replay.verify_integrity()
