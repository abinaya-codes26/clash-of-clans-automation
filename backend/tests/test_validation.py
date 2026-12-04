import pytest
from pydantic import ValidationError

from app.schemas.workflow import (
    WorkflowConnection,
    WorkflowGraph,
    WorkflowNode,
    WorkflowSafetySettings,
)
from app.services.node_catalog import get_node_catalog
from app.services.workflow_validation import validate_node_config, validate_workflow


def test_safety_defaults_and_boundaries():
    defaults = WorkflowSafetySettings()
    assert defaults.minimum_trophy_floor == 0
    assert defaults.maximum_retry_attempts == 3
    assert defaults.disable_gem_spending is True
    assert defaults.require_army_readiness is True

    boundaries = WorkflowSafetySettings(
        minimum_trophy_floor=10000,
        maximum_retry_attempts=10,
        disable_gem_spending=False,
        require_army_readiness=False,
    )
    assert boundaries.minimum_trophy_floor == 10000
    assert boundaries.maximum_retry_attempts == 10


@pytest.mark.parametrize("field,value", [
    ("minimum_trophy_floor", -1),
    ("minimum_trophy_floor", 10001),
    ("maximum_retry_attempts", -1),
    ("maximum_retry_attempts", 11),
])
def test_invalid_safety_numeric_limits(field, value):
    with pytest.raises(ValidationError):
        WorkflowSafetySettings(**{field: value})


@pytest.mark.parametrize("field,value", [
    ("minimum_trophy_floor", "1000"),
    ("maximum_retry_attempts", 3.5),
    ("disable_gem_spending", "true"),
    ("require_army_readiness", 1),
])
def test_invalid_safety_types(field, value):
    with pytest.raises(ValidationError):
        WorkflowSafetySettings(**{field: value})


def test_safety_extra_field_is_rejected():
    with pytest.raises(ValidationError):
        WorkflowSafetySettings(allow_gems=True)


def test_workflow_safety_missing_uses_defaults():
    workflow = WorkflowGraph(
        nodes=[WorkflowNode(id="start-1", type="manual_start")],
    )

    assert workflow.safety.minimum_trophy_floor == 0
    assert workflow.safety.maximum_retry_attempts == 3


@pytest.mark.parametrize("node_type,config,expected_codes", [
    ("scheduled", {}, {"MISSING_CONFIG_FIELD"}),
    ("scheduled", {"schedule": ""}, {"INVALID_CONFIG_VALUE"}),
    ("scheduled", {"schedule": 123}, {"INVALID_CONFIG_TYPE"}),
    ("loot_condition", {}, {"MISSING_CONFIG_FIELD"}),
    ("loot_condition", {"minimum_loot": -1}, {"CONFIG_VALUE_TOO_SMALL"}),
    ("loot_condition", {"minimum_loot": "100", "resource_type": "gold"}, {"INVALID_CONFIG_TYPE"}),
    ("loot_condition", {"minimum_loot": 100, "resource_type": "gems"}, {"INVALID_CONFIG_VALUE"}),
    ("condition", {}, {"MISSING_CONFIG_FIELD"}),
    ("condition", {"expression": ""}, {"INVALID_CONFIG_VALUE"}),
    ("condition", {"expression": 123}, {"INVALID_CONFIG_TYPE"}),
    ("loop", {"maximum_iterations": 5}, {"MISSING_CONFIG_FIELD"}),
    ("loop", {"maximum_iterations": 1001, "exit_condition": "done"}, {"CONFIG_VALUE_TOO_LARGE"}),
    ("loop", {"maximum_iterations": "5", "exit_condition": "done"}, {"INVALID_CONFIG_TYPE"}),
    ("loop", {"maximum_iterations": 5, "exit_condition": "", "delay_seconds": -1}, {"INVALID_CONFIG_VALUE", "CONFIG_VALUE_TOO_SMALL"}),
    ("delay", {}, {"MISSING_CONFIG_FIELD"}),
    ("delay", {"duration_seconds": -1}, {"CONFIG_VALUE_TOO_SMALL"}),
    ("delay", {"duration_seconds": "1"}, {"INVALID_CONFIG_TYPE"}),
    ("custom_script", {}, {"MISSING_CONFIG_FIELD"}),
    ("custom_script", {"script": ""}, {"INVALID_CONFIG_VALUE"}),
    ("custom_script", {"script": 123}, {"INVALID_CONFIG_TYPE"}),
    ("deploy_army", {}, {"MISSING_CONFIG_FIELD"}),
    ("deploy_army", {"strategy": "random"}, {"INVALID_CONFIG_VALUE"}),
    ("deploy_army", {"strategy": "loot", "deployment_delay_seconds": -1}, {"CONFIG_VALUE_TOO_SMALL"}),
    ("deploy_army", {"strategy": 123}, {"INVALID_CONFIG_TYPE"}),
    ("village_management", {}, {"MISSING_CONFIG_FIELD"}),
    ("village_management", {"action": "unknown_action"}, {"INVALID_CONFIG_VALUE"}),
    ("village_management", {"action": 123}, {"INVALID_CONFIG_TYPE"}),
    ("upgrade_walls", {"resource_type": "dark_elixir"}, {"INVALID_CONFIG_VALUE"}),
    ("upgrade_walls", {"minimum_resource": -1}, {"CONFIG_VALUE_TOO_SMALL"}),
    ("upgrade_walls", {"minimum_resource": "100"}, {"INVALID_CONFIG_TYPE"}),
])
def test_node_configuration_negative_cases(node_type, config, expected_codes):
    catalog = {item.type: item for item in get_node_catalog()}
    errors = validate_node_config("node-1", node_type, config, catalog[node_type])
    codes = {error.code for error in errors}
    assert expected_codes <= codes


@pytest.mark.parametrize("node_type,config", [
    ("manual_start", {}),
    ("scheduled", {"schedule": "daily"}),
    ("army_ready", {"minimum_troops": 4, "minimum_hero_health": 80}),
    ("search_match", {"town_hall_min": 10, "town_hall_max": 14, "loot_threshold": 500000}),
    ("loot_condition", {"minimum_loot": 500000, "resource_type": "gold"}),
    ("condition", {"expression": "loot > 500000"}),
    ("loop", {"maximum_iterations": 10, "delay_seconds": 1.5, "exit_condition": "done"}),
    ("delay", {"duration_seconds": 30}),
    ("custom_script", {"script": "return True"}),
    ("deploy_army", {"strategy": "loot", "deployment_delay_seconds": 2}),
    ("return_and_retrain", {}),
    ("village_management", {"action": "collect_resources"}),
    ("upgrade_walls", {"resource_type": "gold", "minimum_resource": 100000}),
])
def test_all_official_nodes_accept_valid_configuration(node_type, config):
    catalog = {item.type: item for item in get_node_catalog()}
    errors = validate_node_config("node-1", node_type, config, catalog[node_type])
    assert errors == []


@pytest.mark.parametrize("node_type", [
    "manual_start", "scheduled", "army_ready", "search_match", "loot_condition",
    "condition", "loop", "delay", "custom_script", "deploy_army",
    "return_and_retrain", "village_management", "upgrade_walls",
])
def test_official_nodes_reject_unknown_configuration_fields(node_type):
    catalog = {item.type: item for item in get_node_catalog()}
    errors = validate_node_config("node-1", node_type, {"unknown_setting": True}, catalog[node_type])

    codes = {error.code for error in errors}
    assert "UNKNOWN_CONFIG_FIELD" in codes


def test_optional_boolean_return_and_retrain_defaults_are_not_required():
    catalog = {item.type: item for item in get_node_catalog()}

    empty_errors = validate_node_config("node-1", "return_and_retrain", {}, catalog["return_and_retrain"])
    valid_errors = validate_node_config(
        "node-1",
        "return_and_retrain",
        {"wait_for_completion": True, "retrain_heroes": False},
        catalog["return_and_retrain"],
    )
    invalid_errors = validate_node_config(
        "node-1",
        "return_and_retrain",
        {"wait_for_completion": "yes"},
        catalog["return_and_retrain"],
    )

    assert empty_errors == []
    assert valid_errors == []
    assert any(error.code == "INVALID_CONFIG_TYPE" for error in invalid_errors)


def test_duplicate_node_ids():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="same", type="start"),
            WorkflowNode(id="same", type="stop"),
        ],
        connections=[],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "DUPLICATE_NODE_ID" in codes


def test_self_connection():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="start"),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="self", source="start-1", target="start-1"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "SELF_CONNECTION" in codes


def test_no_nodes():
    codes = {error.code for error in validate_workflow(WorkflowGraph())}
    assert "NO_NODES" in codes


def test_valid_node_configurations():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="manual-1", type="manual_start", config={}),
            WorkflowNode(id="scheduled-1", type="scheduled", config={"schedule": "daily"}),
            WorkflowNode(id="army-1", type="army_ready", config={
                "minimum_troops": 4,
                "minimum_hero_health": 80,
            }),
            WorkflowNode(id="loot-1", type="loot_condition", config={
                "minimum_loot": 500000,
                "resource_type": "gold",
            }),
            WorkflowNode(id="condition-1", type="condition", config={"expression": "loot > 500000"}),
            WorkflowNode(id="loop-1", type="loop", config={
                "maximum_iterations": 10,
                "delay_seconds": 1.5,
                "exit_condition": "tasks_complete",
            }),
            WorkflowNode(id="delay-1", type="delay", config={"duration_seconds": 30}),
            WorkflowNode(id="script-1", type="custom_script", config={"script": "return True"}),
            WorkflowNode(id="deploy-1", type="deploy_army", config={
                "strategy": "loot",
                "deployment_delay_seconds": 2,
            }),
            WorkflowNode(id="retrain-1", type="return_and_retrain", config={
                "wait_for_completion": True,
                "retrain_heroes": False,
            }),
            WorkflowNode(id="village-1", type="village_management", config={"action": "collect_resources"}),
            WorkflowNode(id="walls-1", type="upgrade_walls", config={
                "resource_type": "gold",
                "minimum_resource": 100000,
            }),
            WorkflowNode(id="stop-1", type="stop", config={}),
        ],
        connections=[],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert not codes & {
        "MISSING_CONFIG_FIELD", "INVALID_CONFIG_TYPE", "INVALID_CONFIG_VALUE",
        "CONFIG_VALUE_TOO_SMALL", "CONFIG_VALUE_TOO_LARGE", "UNKNOWN_CONFIG_FIELD",
    }


def test_search_match_valid_town_hall_range():
    workflow = WorkflowGraph(nodes=[
        WorkflowNode(id="start-1", type="manual_start"),
        WorkflowNode(id="search-1", type="search_match", config={
            "town_hall_min": 10,
            "town_hall_max": 14,
            "loot_threshold": 500000,
        }),
        WorkflowNode(id="stop-1", type="stop"),
    ])

    codes = {error.code for error in validate_workflow(workflow)}
    assert "INVALID_CONFIG_VALUE" not in codes


def test_search_match_equal_minimum_and_maximum():
    workflow = WorkflowGraph(nodes=[
        WorkflowNode(id="start-1", type="manual_start"),
        WorkflowNode(id="search-1", type="search_match", config={
            "town_hall_min": 12,
            "town_hall_max": 12,
        }),
        WorkflowNode(id="stop-1", type="stop"),
    ])

    codes = {error.code for error in validate_workflow(workflow)}
    assert "INVALID_CONFIG_VALUE" not in codes


def test_search_match_missing_optional_fields():
    workflow = WorkflowGraph(nodes=[
        WorkflowNode(id="start-1", type="manual_start"),
        WorkflowNode(id="search-1", type="search_match", config={}),
        WorkflowNode(id="stop-1", type="stop"),
    ])

    codes = {error.code for error in validate_workflow(workflow)}
    assert "MISSING_CONFIG_FIELD" not in codes
    assert "INVALID_CONFIG_VALUE" not in codes


def test_search_match_minimum_greater_than_maximum():
    workflow = WorkflowGraph(nodes=[
        WorkflowNode(id="start-1", type="manual_start"),
        WorkflowNode(id="search-1", type="search_match", config={
            "town_hall_min": 15,
            "town_hall_max": 12,
        }),
        WorkflowNode(id="stop-1", type="stop"),
    ])

    errors = validate_workflow(workflow)
    assert any(
        error.code == "INVALID_CONFIG_VALUE"
        and "town_hall_min greater than town_hall_max" in error.message
        for error in errors
    )


def test_search_match_invalid_field_types():
    workflow = WorkflowGraph(nodes=[
        WorkflowNode(id="start-1", type="manual_start"),
        WorkflowNode(id="search-1", type="search_match", config={
            "town_hall_min": "10",
            "town_hall_max": 12,
            "loot_threshold": 100.5,
        }),
        WorkflowNode(id="stop-1", type="stop"),
    ])

    codes = {error.code for error in validate_workflow(workflow)}
    assert "INVALID_CONFIG_TYPE" in codes


def test_missing_required_node_configuration():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="trigger-1", type="manual_start"),
            WorkflowNode(id="loot-1", type="loot_condition", config={}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "MISSING_CONFIG_FIELD" in codes


def test_invalid_config_types_and_bounds():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="trigger-1", type="manual_start"),
            WorkflowNode(id="army-1", type="army_ready", config={
                "minimum_troops": "many",
                "minimum_hero_health": 101,
            }),
            WorkflowNode(id="loop-1", type="loop", config={
                "maximum_iterations": 0,
                "delay_seconds": -1,
                "exit_condition": "tasks_complete",
            }),
            WorkflowNode(id="stop-1", type="stop"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "INVALID_CONFIG_TYPE" in codes
    assert "CONFIG_VALUE_TOO_LARGE" in codes
    assert "CONFIG_VALUE_TOO_SMALL" in codes


def test_invalid_enum_and_unknown_config():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="trigger-1", type="manual_start"),
            WorkflowNode(id="deploy-1", type="deploy_army", config={
                "strategy": "random",
                "unknown_setting": True,
            }),
            WorkflowNode(id="stop-1", type="stop"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "MISSING_CONFIG_FIELD" not in codes
    assert "INVALID_CONFIG_VALUE" in codes
    assert "UNKNOWN_CONFIG_FIELD" in codes


def test_valid_army_ready_yes_no_branches():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="army-1", type="army_ready", config={"minimum_troops": 4}),
            WorkflowNode(id="deploy-1", type="deploy_army", config={"strategy": "loot"}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="army-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="army-1", target="deploy-1", source_port="yes", target_port="in"),
            WorkflowConnection(id="link-3", source="army-1", target="stop-1", source_port="no", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert not codes & {
        "MISSING_BRANCH_CONNECTION", "DUPLICATE_BRANCH_CONNECTION",
        "UNKNOWN_SOURCE_PORT", "INVALID_BRANCH_CONNECTION",
    }


def test_army_ready_missing_yes_branch():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="army-1", type="army_ready"),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="army-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="army-1", target="stop-1", source_port="no", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "MISSING_BRANCH_CONNECTION" in codes


def test_army_ready_missing_no_branch():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="army-1", type="army_ready"),
            WorkflowNode(id="deploy-1", type="deploy_army", config={"strategy": "loot"}),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="army-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="army-1", target="deploy-1", source_port="yes", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "MISSING_BRANCH_CONNECTION" in codes


def test_army_ready_duplicate_yes_branch():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="army-1", type="army_ready"),
            WorkflowNode(id="deploy-1", type="deploy_army", config={"strategy": "loot"}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="army-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="army-1", target="deploy-1", source_port="yes", target_port="in"),
            WorkflowConnection(id="link-3", source="army-1", target="stop-1", source_port="yes", target_port="in"),
            WorkflowConnection(id="link-4", source="army-1", target="stop-1", source_port="no", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "DUPLICATE_BRANCH_CONNECTION" in codes


def test_army_ready_duplicate_no_branch():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="army-1", type="army_ready"),
            WorkflowNode(id="deploy-1", type="deploy_army", config={"strategy": "loot"}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="army-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="army-1", target="deploy-1", source_port="yes", target_port="in"),
            WorkflowConnection(id="link-3", source="army-1", target="stop-1", source_port="no", target_port="in"),
            WorkflowConnection(id="link-4", source="army-1", target="deploy-1", source_port="no", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "DUPLICATE_BRANCH_CONNECTION" in codes


def test_valid_branch_connections():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="condition-1", type="condition", config={"expression": "loot > 100"}),
            WorkflowNode(id="loot-1", type="loot_condition", config={"minimum_loot": 100}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="condition-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="condition-1", target="loot-1", source_port="yes", target_port="in"),
            WorkflowConnection(id="link-3", source="condition-1", target="stop-1", source_port="no", target_port="in"),
            WorkflowConnection(id="link-4", source="loot-1", target="stop-1", source_port="yes", target_port="in"),
            WorkflowConnection(id="link-5", source="loot-1", target="stop-1", source_port="no", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert not codes & {
        "UNKNOWN_SOURCE_PORT", "UNKNOWN_TARGET_PORT", "MISSING_BRANCH_CONNECTION",
        "DUPLICATE_BRANCH_CONNECTION", "INVALID_BRANCH_CONNECTION",
    }


def test_invalid_source_and_target_ports():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="stop-1", source_port="missing", target_port="missing"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "UNKNOWN_SOURCE_PORT" in codes
    assert "UNKNOWN_TARGET_PORT" in codes


def test_duplicate_and_missing_branch_connections():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="condition-1", type="condition", config={"expression": "ready"}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="condition-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="condition-1", target="stop-1", source_port="yes", target_port="in"),
            WorkflowConnection(id="link-3", source="condition-1", target="stop-1", source_port="yes", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "DUPLICATE_BRANCH_CONNECTION" in codes
    assert "MISSING_BRANCH_CONNECTION" in codes


def test_invalid_branch_port_name():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="condition-1", type="condition", config={"expression": "ready"}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="condition-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="condition-1", target="stop-1", source_port="maybe", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "UNKNOWN_SOURCE_PORT" in codes
    assert "INVALID_BRANCH_CONNECTION" in codes
    assert "MISSING_BRANCH_CONNECTION" in codes


def test_valid_loop_branches_and_loop_back():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="loop-1", type="loop", config={
                "maximum_iterations": 25,
                "delay_seconds": 2,
                "exit_condition": "loop_complete",
            }),
            WorkflowNode(id="action-1", type="delay", config={"duration_seconds": 1}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="loop-1", target="action-1", source_port="loop", target_port="in"),
            WorkflowConnection(id="link-3", source="action-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-4", source="loop-1", target="stop-1", source_port="exit", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert not codes & {
        "MISSING_CONFIG_FIELD", "MISSING_BRANCH_CONNECTION", "INVALID_LOOP_TARGET",
        "DUPLICATE_BRANCH_CONNECTION", "CYCLE_DETECTED",
    }


def test_loop_missing_return_connection():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="loop-1", type="loop", config={
                "maximum_iterations": 5,
                "exit_condition": "done",
            }),
            WorkflowNode(id="action-1", type="delay", config={"duration_seconds": 1}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="loop-1", target="action-1", source_port="loop", target_port="in"),
            WorkflowConnection(id="link-3", source="loop-1", target="stop-1", source_port="exit", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "MISSING_LOOP_RETURN" in codes


def test_loop_to_loop_connection_is_rejected():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="loop-1", type="loop", config={"maximum_iterations": 5, "exit_condition": "done"}),
            WorkflowNode(id="loop-2", type="loop", config={"maximum_iterations": 5, "exit_condition": "done"}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="loop-1", target="loop-2", source_port="loop", target_port="in"),
            WorkflowConnection(id="link-3", source="loop-1", target="stop-1", source_port="exit", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "INVALID_LOOP_TARGET" in codes


def test_loop_only_branch_is_rejected():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="loop-1", type="loop", config={"maximum_iterations": 5, "exit_condition": "done"}),
            WorkflowNode(id="action-1", type="delay", config={"duration_seconds": 1}),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="loop-1", target="action-1", source_port="loop", target_port="in"),
            WorkflowConnection(id="link-3", source="action-1", target="loop-1", source_port="out", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "MISSING_BRANCH_CONNECTION" in codes


def test_loop_exit_only_branch_is_rejected():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="loop-1", type="loop", config={"maximum_iterations": 5, "exit_condition": "done"}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="loop-1", target="stop-1", source_port="exit", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "MISSING_BRANCH_CONNECTION" in codes


def test_valid_loop_exit_path():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="loop-1", type="loop", config={"maximum_iterations": 5, "exit_condition": "done"}),
            WorkflowNode(id="action-1", type="delay", config={"duration_seconds": 1}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="loop-1", target="action-1", source_port="loop", target_port="in"),
            WorkflowConnection(id="link-3", source="action-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-4", source="loop-1", target="stop-1", source_port="exit", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert not codes & {"MISSING_LOOP_RETURN", "INVALID_LOOP_TARGET", "CYCLE_DETECTED"}


def test_multiple_independent_loops():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="loop-1", type="loop", config={"maximum_iterations": 5, "exit_condition": "done-one"}),
            WorkflowNode(id="action-1", type="delay", config={"duration_seconds": 1}),
            WorkflowNode(id="loop-2", type="loop", config={"maximum_iterations": 5, "exit_condition": "done-two"}),
            WorkflowNode(id="action-2", type="delay", config={"duration_seconds": 1}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="loop-1", target="action-1", source_port="loop", target_port="in"),
            WorkflowConnection(id="link-3", source="action-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-4", source="loop-1", target="loop-2", source_port="exit", target_port="in"),
            WorkflowConnection(id="link-5", source="loop-2", target="action-2", source_port="loop", target_port="in"),
            WorkflowConnection(id="link-6", source="action-2", target="loop-2", source_port="out", target_port="in"),
            WorkflowConnection(id="link-7", source="loop-2", target="stop-1", source_port="exit", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert not codes & {"MISSING_LOOP_RETURN", "INVALID_LOOP_TARGET", "CYCLE_DETECTED"}


def test_loop_missing_branches():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="loop-1", type="loop", config={
                "maximum_iterations": 5,
                "exit_condition": "done",
            }),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="loop-1", source_port="out", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "MISSING_BRANCH_CONNECTION" in codes


def test_loop_missing_exit_condition_and_invalid_limit():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="loop-1", type="loop", config={"maximum_iterations": 1001}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "MISSING_CONFIG_FIELD" in codes
    assert "CONFIG_VALUE_TOO_LARGE" in codes


def test_illegal_cycle_without_loop_back_edge():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="action-1", type="delay", config={"duration_seconds": 1}),
            WorkflowNode(id="action-2", type="delay", config={"duration_seconds": 1}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="action-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="action-1", target="action-2", source_port="out", target_port="in"),
            WorkflowConnection(id="link-3", source="action-2", target="action-1", source_port="out", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "CYCLE_DETECTED" in codes


def test_loop_cannot_loop_back_to_itself():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="loop-1", type="loop", config={
                "maximum_iterations": 5,
                "exit_condition": "done",
            }),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-1", source="start-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-2", source="loop-1", target="loop-1", source_port="loop", target_port="in"),
            WorkflowConnection(id="link-3", source="loop-1", target="stop-1", source_port="exit", target_port="in"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert "SELF_CONNECTION" in codes
    assert "INVALID_LOOP_TARGET" in codes


def test_legacy_alias_configuration_is_accepted():
    workflow = WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="start"),
            WorkflowNode(id="target-1", type="find_target", config={"town_hall_level": 12}),
            WorkflowNode(id="deploy-1", type="deploy_troops", config={"strategy": "loot"}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
    )

    codes = {error.code for error in validate_workflow(workflow)}
    assert not codes & {
        "MISSING_CONFIG_FIELD", "INVALID_CONFIG_TYPE", "INVALID_CONFIG_VALUE",
        "CONFIG_VALUE_TOO_SMALL", "CONFIG_VALUE_TOO_LARGE", "UNKNOWN_CONFIG_FIELD",
    }
