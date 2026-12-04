from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_node_catalog():
    response = client.get("/api/nodes")

    assert response.status_code == 200
    catalog = {item["type"]: item for item in response.json()}
    wireframe_types = {
        "manual_start", "scheduled", "army_ready", "search_match", "loot_condition",
        "condition", "loop", "delay", "custom_script", "deploy_army",
        "return_and_retrain", "village_management", "upgrade_walls",
    }
    assert wireframe_types <= catalog.keys()

    assert {port["id"] for port in catalog["condition"]["outputs"]} == {"yes", "no"}
    assert {port["id"] for port in catalog["loot_condition"]["outputs"]} == {"yes", "no"}
    assert {port["id"] for port in catalog["loop"]["outputs"]} == {"loop", "exit"}


def test_valid_workflow():
    response = client.post("/api/workflows/validate", json={
        "name": "Simple raid",
        "nodes": [
            {"id": "start-1", "type": "start"},
            {"id": "find-1", "type": "find_target", "config": {"town_hall_level": 12}},
            {"id": "stop-1", "type": "stop"},
        ],
        "connections": [
            {"id": "link-1", "source": "start-1", "target": "find-1"},
            {"id": "link-2", "source": "find-1", "target": "stop-1"},
        ],
    })

    assert response.status_code == 200
    assert response.json()["valid"] is True
    assert response.json()["errors"] == []


def test_unknown_and_disconnected_nodes():
    response = client.post("/api/workflows/validate", json={
        "nodes": [
            {"id": "start-1", "type": "start"},
            {"id": "unknown-1", "type": "not_a_node"},
            {"id": "stop-1", "type": "stop"},
            {"id": "alone-1", "type": "deploy_troops"},
        ],
        "connections": [
            {"id": "link-1", "source": "start-1", "target": "stop-1"},
        ],
    })

    body = response.json()
    codes = {error["code"] for error in body["errors"]}
    assert body["valid"] is False
    assert "UNKNOWN_NODE_TYPE" in codes
    assert "DISCONNECTED_NODE" in codes


def test_unknown_connection_nodes():
    response = client.post("/api/workflows/validate", json={
        "nodes": [
            {"id": "start-1", "type": "start"},
            {"id": "stop-1", "type": "stop"},
        ],
        "connections": [
            {"id": "bad-source", "source": "missing", "target": "stop-1"},
            {"id": "bad-target", "source": "start-1", "target": "missing"},
        ],
    })

    body = response.json()
    codes = {error["code"] for error in body["errors"]}
    assert "UNKNOWN_SOURCE_NODE" in codes
    assert "UNKNOWN_TARGET_NODE" in codes


def test_cycle_is_rejected():
    response = client.post("/api/workflows/validate", json={
        "nodes": [
            {"id": "start-1", "type": "start"},
            {"id": "loop-1", "type": "condition"},
            {"id": "stop-1", "type": "stop"},
        ],
        "connections": [
            {"id": "link-1", "source": "start-1", "target": "loop-1"},
            {"id": "link-2", "source": "loop-1", "target": "stop-1"},
            {"id": "link-3", "source": "stop-1", "target": "loop-1"},
        ],
    })

    body = response.json()
    codes = {error["code"] for error in body["errors"]}
    assert "CYCLE_DETECTED" in codes
    assert "STOP_NODE_HAS_OUTPUT" in codes


def test_malformed_request_has_structured_error():
    response = client.post("/api/workflows/validate", json={"nodes": "not-a-list"})

    assert response.status_code == 422
    body = response.json()
    assert body["valid"] is False
    assert body["errors"]
    assert body["errors"][0]["code"] == "INVALID_REQUEST"
