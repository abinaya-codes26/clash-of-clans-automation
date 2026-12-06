import time

from fastapi.testclient import TestClient

from app.main import create_app

workflow_request = {
    "workflow_id": "workflow-test",
    "name": "Recovery test",
    "nodes": [
        {"id": "start-1", "kind": "start", "label": "Start"},
        {"id": "army-1", "kind": "checkArmy", "label": "Check Army"},
        {"id": "attack-1", "kind": "attack", "label": "Attack"},
        {"id": "end-1", "kind": "end", "label": "End"},
    ],
    "connections": [
        {"id": "edge-1", "source": "start-1", "target": "army-1"},
        {"id": "edge-2", "source": "army-1", "target": "attack-1"},
        {"id": "edge-3", "source": "attack-1", "target": "end-1"},
    ],
}


def _wait_for_status(client: TestClient, execution_id: str, expected: str) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = client.get(f"/api/executions/{execution_id}")
        assert response.status_code == 200
        execution = response.json()
        if execution["status"] == expected:
            return execution
        time.sleep(0.01)
    raise AssertionError(f"Execution did not reach status '{expected}'.")


def test_restart_recovers_checkpoint_and_resumes_remaining_steps(tmp_path):
    database_path = tmp_path / "recovery.sqlite3"
    with TestClient(create_app(database_path, simulated_step_delay_seconds=0.15)) as client:
        response = client.post("/api/executions", json=workflow_request)
        assert response.status_code == 202
        execution_id = response.json()["id"]

        deadline = time.monotonic() + 5
        interrupted_at_step = None
        while time.monotonic() < deadline:
            execution = client.get(f"/api/executions/{execution_id}").json()
            if execution["steps"][1]["status"] == "running":
                interrupted_at_step = execution
                break
            time.sleep(0.01)

        assert interrupted_at_step is not None
        assert interrupted_at_step["steps"][0]["status"] == "completed"
        assert interrupted_at_step["last_checkpoint"]["step_id"] == "start-1"

    with TestClient(create_app(database_path, simulated_step_delay_seconds=0.01)) as client:
        recovered = client.get(f"/api/executions/{execution_id}").json()
        assert recovered["status"] == "interrupted"
        assert recovered["steps"][0]["status"] == "completed"
        assert recovered["steps"][1]["status"] == "interrupted"
        assert recovered["completed_steps"] == ["start-1"]

        resumed = client.post(f"/api/executions/{execution_id}/resume")
        assert resumed.status_code == 202
        completed = _wait_for_status(client, execution_id, "completed")

    assert completed["completed_steps"] == ["start-1", "army-1", "attack-1", "end-1"]
    assert completed["steps"][0]["attempts"] == 1
    assert completed["steps"][1]["attempts"] == 2
    assert completed["last_checkpoint"]["step_id"] == "end-1"
    assert completed["completed_at"]


def test_failed_step_is_visible_and_can_resume_without_repeating_completed_steps(tmp_path):
    database_path = tmp_path / "failure.sqlite3"

    async def fail_attack(step: dict) -> None:
        if step["step_id"] == "attack-1":
            raise RuntimeError("Simulated unexpected step failure")

    with TestClient(create_app(database_path, step_runner=fail_attack)) as client:
        response = client.post("/api/executions", json=workflow_request)
        assert response.status_code == 202
        execution_id = response.json()["id"]
        failed = _wait_for_status(client, execution_id, "failed")
        assert failed["steps"][0]["status"] == "completed"
        assert failed["steps"][1]["status"] == "completed"
        assert failed["steps"][2]["status"] == "failed"
        assert failed["steps"][2]["last_error"] == "Simulated unexpected step failure"

    with TestClient(create_app(database_path, simulated_step_delay_seconds=0.01)) as client:
        resumed = client.post(f"/api/executions/{execution_id}/resume")
        assert resumed.status_code == 202
        completed = _wait_for_status(client, execution_id, "completed")

    assert completed["steps"][0]["attempts"] == 1
    assert completed["steps"][1]["attempts"] == 1
    assert completed["steps"][2]["attempts"] == 2


def test_idempotency_key_returns_existing_execution(tmp_path):
    with TestClient(create_app(tmp_path / "idempotency.sqlite3", simulated_step_delay_seconds=0.1)) as client:
        first = client.post(
            "/api/executions",
            json=workflow_request,
            headers={"Idempotency-Key": "request-123"},
        )
        retry = client.post(
            "/api/executions",
            json=workflow_request,
            headers={"Idempotency-Key": "request-123"},
        )

        assert first.status_code == 202
        assert retry.status_code == 200
        assert retry.json()["id"] == first.json()["id"]
        assert len(client.get("/api/executions").json()) == 1


def test_condition_runs_only_selected_branch(tmp_path):
    request = {
        "workflow_id": "conditional-workflow",
        "name": "NO branch",
        "nodes": [
            {"id": "start-1", "kind": "start", "label": "Start"},
            {"id": "condition-1", "kind": "condition", "label": "Condition", "config": {"simulatedOutcome": "no"}},
            {"id": "yes-1", "kind": "attack", "label": "YES action"},
            {"id": "no-1", "kind": "returnHome", "label": "NO action"},
        ],
        "connections": [
            {"id": "yes-edge", "source": "start-1", "target": "condition-1"},
            {"id": "yes-branch", "source": "condition-1", "source_handle": "yes", "target": "yes-1"},
            {"id": "no-branch", "source": "condition-1", "sourceHandle": "no", "target": "no-1"},
        ],
    }

    with TestClient(create_app(tmp_path / "branch.sqlite3", simulated_step_delay_seconds=0)) as client:
        response = client.post("/api/executions", json=request)
        assert response.status_code == 202
        completed = _wait_for_status(client, response.json()["id"], "completed")

    steps = {step["step_id"]: step for step in completed["steps"]}
    assert steps["no-1"]["status"] == "completed"
    assert steps["yes-1"]["status"] == "skipped"
