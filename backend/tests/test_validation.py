import pytest
from pydantic import ValidationError

from app.schemas.workflow import (
    WorkflowConnection,
    WorkflowGraph,
    WorkflowNode,
    WorkflowSafetySettings,
)
from app.services.workflow_validation import validate_workflow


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
