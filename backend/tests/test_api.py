from fastapi.testclient import TestClient

from escalation_lab.api import app


client = TestClient(app)


def test_demo_workflow_requires_approval_before_publish() -> None:
    response = client.post("/api/investigations", json={"case_id": "case-001"})
    assert response.status_code == 200
    investigation = response.json()
    assert investigation["status"] == "awaiting_approval"
    assert investigation["escalation"]["claim_evidence"]

    blocked = client.post(f"/api/investigations/{investigation['investigation_id']}/publish")
    assert blocked.status_code == 409

    approved = client.post(
        f"/api/investigations/{investigation['investigation_id']}/approval",
        json={"decision": "approved", "reviewer": "Demo reviewer", "reason": "Evidence checked"},
    )
    assert approved.status_code == 200
    published = client.post(f"/api/investigations/{investigation['investigation_id']}/publish")
    assert published.status_code == 200
    assert published.json()["published"] is False
    assert published.json()["mode"] == "dry-run"


def test_simulated_tool_failure_retries_and_replay_is_recorded() -> None:
    response = client.post(
        "/api/investigations", json={"case_id": "case-003", "simulate_failure": True}
    )
    investigation = response.json()
    assert investigation["metrics"]["retries"] == 2
    assert investigation["tool_runs"][0]["status"] == "retried"
    replay = client.post(f"/api/investigations/{investigation['investigation_id']}/replay")
    assert replay.status_code == 200
    assert "recorded tool result" in replay.json()["tool_runs"][0]["detail"]


def test_replay_preserves_recorded_human_decision() -> None:
    started = client.post("/api/investigations", json={"case_id": "case-004"}).json()
    approved = client.post(
        f"/api/investigations/{started['investigation_id']}/approval",
        json={"decision": "approved", "reviewer": "QA reviewer", "reason": "Evidence checked"},
    ).json()
    replayed = client.post(f"/api/investigations/{approved['investigation_id']}/replay").json()
    assert replayed["status"] == "approved"
    assert replayed["approval"]["reviewer"] == "QA reviewer"


def test_health_discloses_read_only_demo() -> None:
    health = client.get("/health").json()
    assert health == {"status": "ok", "demo_mode": True, "mutation_tools": False, "cases": 30}
