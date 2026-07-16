from fastapi.testclient import TestClient

import escalation_lab.api as api_module
from escalation_lab.api import app
from escalation_lab.config import LiveModelSettings, ModelExecutionGate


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
    assert replay.json()["tool_runs"] == investigation["tool_runs"]
    assert replay.json()["provenance"]["tool_results"] == "recorded"


def test_replay_preserves_recorded_human_decision() -> None:
    started = client.post("/api/investigations", json={"case_id": "case-004"}).json()
    approved = client.post(
        f"/api/investigations/{started['investigation_id']}/approval",
        json={"decision": "approved", "reviewer": "QA reviewer", "reason": "Evidence checked"},
    ).json()
    replayed = client.post(f"/api/investigations/{approved['investigation_id']}/replay").json()
    assert replayed["status"] == "approved"
    assert replayed["approval"]["reviewer"] == "QA reviewer"


def test_approval_is_redacted_before_storage_sealing_replay_and_export() -> None:
    started = client.post("/api/investigations", json={"case_id": "case-007"}).json()
    investigation_id = started["investigation_id"]
    email = "approver@example.com"
    secret = "sk-approvalsecret12345"

    approved_response = client.post(
        f"/api/investigations/{investigation_id}/approval",
        json={
            "decision": "approved",
            "reviewer": email,
            "reason": f"Evidence checked with temporary value {secret}",
        },
    )

    assert approved_response.status_code == 200
    stored = api_module.investigations.get(investigation_id)
    assert stored.replay.verify_integrity()
    fetched = client.get(f"/api/investigations/{investigation_id}")
    replayed = client.post(f"/api/investigations/{investigation_id}/replay")
    json_export = client.get(f"/api/investigations/{investigation_id}/export.json")
    markdown_export = client.get(f"/api/investigations/{investigation_id}/export.md")

    assert replayed.status_code == 200
    replayed_model = api_module.investigations.get(
        replayed.json()["investigation_id"]
    )
    assert replayed_model.replay.verify_integrity()
    surfaces = (
        approved_response.text,
        stored.model_dump_json(),
        fetched.text,
        replayed.text,
        json_export.text,
        markdown_export.text,
    )
    for surface in surfaces:
        assert email not in surface
        assert secret not in surface
    assert "[REDACTED]" in approved_response.text


def test_health_discloses_read_only_demo() -> None:
    health = client.get("/health").json()
    assert health == {"status": "ok", "demo_mode": True, "mutation_tools": False, "cases": 30}


def test_capabilities_disclose_no_environment_values(monkeypatch) -> None:
    disabled = LiveModelSettings(enabled=False, api_key="must-not-appear")
    monkeypatch.setattr(api_module, "live_model_settings", disabled)
    monkeypatch.setattr(api_module, "model_gate", ModelExecutionGate(disabled))

    payload = client.get("/api/capabilities").json()

    assert payload["public_default"] == "deterministic"
    assert payload["live_model"]["enabled"] is False
    assert "must-not-appear" not in str(payload)
    assert "api_key" not in str(payload)


def test_model_mode_is_unavailable_without_private_configuration(monkeypatch) -> None:
    disabled = LiveModelSettings(enabled=False)
    monkeypatch.setattr(api_module, "live_model_settings", disabled)
    monkeypatch.setattr(api_module, "model_gate", ModelExecutionGate(disabled))
    monkeypatch.setattr(api_module, "_model_adapter", None)

    response = client.post(
        "/api/investigations", json={"case_id": "case-001", "mode": "model"}
    )

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Live model execution is disabled in this deployment"
    }
    assert api_module._model_adapter is None


def test_exports_include_explicit_provenance() -> None:
    investigation = client.post(
        "/api/investigations", json={"case_id": "case-005"}
    ).json()

    payload = client.get(
        f"/api/investigations/{investigation['investigation_id']}/export.json"
    ).json()
    markdown = client.get(
        f"/api/investigations/{investigation['investigation_id']}/export.md"
    ).text

    assert payload["provenance"]["execution_mode"] == "deterministic"
    assert payload["model_run"] is None
    assert "## Run provenance" in markdown
    assert "Model: not used" in markdown


def test_replay_rejects_a_modified_bundle() -> None:
    investigation = client.post(
        "/api/investigations", json={"case_id": "case-006"}
    ).json()
    stored = api_module.investigations.get(investigation["investigation_id"])
    stored.replay.ticket["customer_report"] = "tampered"

    response = client.post(
        f"/api/investigations/{investigation['investigation_id']}/replay"
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Replay integrity verification failed"
