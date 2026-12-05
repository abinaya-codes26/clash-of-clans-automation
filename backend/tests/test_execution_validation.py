from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "validation.sqlite3")) as test_client:
        yield test_client


def frontend_workflow_request() -> dict:
    return {
        "workflow_id": "workflow-validation-test",
        "name": "Frontend workflow",
        "nodes": [
            {"id": "start-1", "kind": "start", "label": "Start", "config": {"trigger": "manual"}},
            {
                "id": "army-1",
                "kind": "checkArmy",
                "label": "Check Army",
                "config": {"minimumTroops": 4, "minimumHeroHealth": 80},
            },
            {
                "id": "search-1",
                "kind": "searchOpponent",
                "label": "Search Opponent",
                "config": {"searchStrategy": "balanced", "searchTimeout": 60},
            },
            {
                "id": "loot-1",
                "kind": "checkLoot",
                "label": "Check Loot",
                "config": {
                    "minimumGold": 100000,
                    "minimumElixir": 100000,
                    "includeDarkElixir": False,
                },
            },
            {
                "id": "condition-1",
                "kind": "condition",
                "label": "Condition",
                "config": {"check": "lootSufficient", "simulatedOutcome": "yes"},
            },
            {
                "id": "attack-1",
                "kind": "attack",
                "label": "Attack",
                "config": {"deploymentPattern": "balanced", "simulatedDuration": 45},
            },
            {
                "id": "home-1",
                "kind": "returnHome",
                "label": "Return Home",
                "config": {"waitForResults": True},
            },
            {
                "id": "retrain-1",
                "kind": "retrainArmy",
                "label": "Retrain Army",
                "config": {"trainingPreset": "saved", "queueSpells": True},
            },
            {
                "id": "end-1",
                "kind": "end",
                "label": "End",
                "config": {"outcome": "complete"},
            },
        ],
        "connections": [
            {"id": "edge-1", "source": "start-1", "target": "army-1", "source_handle": None},
            {"id": "edge-2", "source": "army-1", "target": "search-1", "source_handle": None},
            {"id": "edge-3", "source": "search-1", "target": "loot-1", "source_handle": None},
            {"id": "edge-4", "source": "loot-1", "target": "condition-1", "source_handle": None},
            {"id": "edge-5", "source": "condition-1", "target": "attack-1", "source_handle": "yes"},
            {"id": "edge-6", "source": "condition-1", "target": "home-1", "source_handle": "no"},
            {"id": "edge-7", "source": "attack-1", "target": "home-1", "source_handle": None},
            {"id": "edge-8", "source": "home-1", "target": "retrain-1", "source_handle": None},
            {"id": "edge-9", "source": "retrain-1", "target": "end-1", "source_handle": None},
        ],
    }


def test_valid_frontend_workflow_is_validated_without_creating_execution(client):
    response = client.post("/api/executions/validate", json=frontend_workflow_request())

    assert response.status_code == 200
    assert response.json() == {"valid": True, "errors": []}
    assert client.get("/api/executions").json() == []


def test_unknown_frontend_node_kind_returns_structured_error(client):
    request = frontend_workflow_request()
    request["nodes"][1]["kind"] = "unknownNode"

    response = client.post("/api/executions/validate", json=request)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert {
        "code": "UNKNOWN_NODE_KIND",
        "message": "Node 'army-1' uses unsupported kind 'unknownNode'.",
        "field": "nodes[1].kind",
    } in body["errors"]


@pytest.mark.parametrize(
    ("node_index", "field", "value", "expected_code"),
    [
        (1, "minimumTroops", 301, "CONFIG_VALUE_TOO_LARGE"),
        (1, "minimumTroops", 10**400, "CONFIG_VALUE_TOO_LARGE"),
        (1, "minimumHeroHealth", "high", "INVALID_CONFIG_TYPE"),
        (2, "searchStrategy", "fastest", "INVALID_CONFIG_VALUE"),
        (3, "minimumGold", 10001, "INVALID_CONFIG_STEP"),
        (4, "simulatedOutcome", "maybe", "INVALID_CONFIG_VALUE"),
    ],
)
def test_invalid_frontend_config_returns_structured_error(
    client,
    node_index,
    field,
    value,
    expected_code,
):
    request = frontend_workflow_request()
    request["nodes"][node_index]["config"][field] = value

    response = client.post("/api/executions/validate", json=request)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert any(
        error["code"] == expected_code
        and error["field"] == f"nodes[{node_index}].config.{field}"
        for error in body["errors"]
    )


def test_unknown_frontend_config_field_is_rejected(client):
    request = frontend_workflow_request()
    request["nodes"][1]["config"]["armyStrategy"] = "balanced"

    response = client.post("/api/executions/validate", json=request)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert any(
        error["code"] == "UNKNOWN_CONFIG_FIELD"
        and error["field"] == "nodes[1].config.armyStrategy"
        for error in body["errors"]
    )


@pytest.mark.parametrize(
    ("connection_index", "source_handle", "expected_code"),
    [
        (4, "next", "INVALID_SOURCE_HANDLE"),
        (0, "out", "INVALID_SOURCE_HANDLE"),
    ],
)
def test_invalid_frontend_source_handle_is_rejected(
    client,
    connection_index,
    source_handle,
    expected_code,
):
    request = frontend_workflow_request()
    request["connections"][connection_index]["source_handle"] = source_handle

    response = client.post("/api/executions/validate", json=request)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert any(
        error["code"] == expected_code
        and error["field"] == f"connections[{connection_index}].source_handle"
        for error in body["errors"]
    )


def test_unknown_connection_nodes_are_rejected(client):
    request = frontend_workflow_request()
    request["connections"][0]["source"] = "missing"

    response = client.post("/api/executions/validate", json=request)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert any(error["code"] == "UNKNOWN_SOURCE_NODE" for error in body["errors"])


def test_end_node_cannot_have_outgoing_connection(client):
    request = frontend_workflow_request()
    request["connections"].append({
        "id": "edge-end",
        "source": "end-1",
        "target": "home-1",
        "source_handle": None,
    })

    response = client.post("/api/executions/validate", json=request)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert any(error["code"] == "NODE_HAS_NO_OUTPUT" for error in body["errors"])


def test_validation_does_not_change_existing_workflow_validation(client):
    request = deepcopy(frontend_workflow_request())
    response = client.post("/api/workflows/validate", json=request)

    assert response.status_code == 422
    body = response.json()
    assert body["valid"] is False
    assert body["errors"]
