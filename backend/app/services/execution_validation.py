import math
from typing import Any

from app.schemas.execution import ExecutionValidationRequest
from app.schemas.workflow import ValidationErrorDetail


NODE_CONFIG_RULES: dict[str, dict[str, dict[str, Any]]] = {
    "start": {
        "trigger": {"type": "string", "enum": {"manual", "scheduled"}},
    },
    "checkArmy": {
        "minimumTroops": {"type": "number", "minimum": 1, "maximum": 300, "step": 1},
        "minimumHeroHealth": {"type": "number", "minimum": 0, "maximum": 100, "step": 5},
    },
    "searchOpponent": {
        "searchStrategy": {
            "type": "string",
            "enum": {"balanced", "resources", "trophies"},
        },
        "searchTimeout": {"type": "number", "minimum": 10, "maximum": 300, "step": 10},
    },
    "checkLoot": {
        "minimumGold": {
            "type": "number",
            "minimum": 0,
            "maximum": 10000000,
            "step": 10000,
        },
        "minimumElixir": {
            "type": "number",
            "minimum": 0,
            "maximum": 10000000,
            "step": 10000,
        },
        "includeDarkElixir": {"type": "boolean"},
    },
    "condition": {
        "check": {"type": "string", "enum": {"lootSufficient", "armyReady", "always"}},
        "simulatedOutcome": {"type": "string", "enum": {"yes", "no"}},
    },
    "attack": {
        "deploymentPattern": {
            "type": "string",
            "enum": {"balanced", "perimeter", "focused"},
        },
        "simulatedDuration": {"type": "number", "minimum": 5, "maximum": 180, "step": 5},
    },
    "returnHome": {
        "waitForResults": {"type": "boolean"},
    },
    "retrainArmy": {
        "trainingPreset": {"type": "string", "enum": {"saved", "ground", "air"}},
        "queueSpells": {"type": "boolean"},
    },
    "end": {
        "outcome": {"type": "string", "enum": {"complete", "stopped"}},
    },
}

NODE_INPUT_KINDS = frozenset(NODE_CONFIG_RULES) - {"start"}
NODE_OUTPUT_KINDS = frozenset(NODE_CONFIG_RULES) - {"end"}
CONDITION_SOURCE_HANDLES = frozenset({"yes", "no"})


def _validate_config(
    node_id: str,
    node_kind: str,
    config: dict[str, Any],
    node_index: int,
) -> list[ValidationErrorDetail]:
    errors: list[ValidationErrorDetail] = []
    rules = NODE_CONFIG_RULES[node_kind]
    field_prefix = f"nodes[{node_index}].config"

    for field_name in sorted(rules.keys() - config.keys()):
        errors.append(ValidationErrorDetail(
            code="MISSING_CONFIG_FIELD",
            message=f"Node '{node_id}' of kind '{node_kind}' requires configuration field '{field_name}'.",
            field=f"{field_prefix}.{field_name}",
        ))

    for field_name in sorted(config.keys() - rules.keys()):
        errors.append(ValidationErrorDetail(
            code="UNKNOWN_CONFIG_FIELD",
            message=f"Node '{node_id}' of kind '{node_kind}' has unknown configuration field '{field_name}'.",
            field=f"{field_prefix}.{field_name}",
        ))

    for field_name, value in config.items():
        field_rules = rules.get(field_name)
        if field_rules is None:
            continue

        field_type = field_rules["type"]
        if field_type == "number":
            valid_type = (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and (isinstance(value, int) or math.isfinite(value))
            )
        elif field_type == "boolean":
            valid_type = isinstance(value, bool)
        else:
            valid_type = isinstance(value, str)

        if not valid_type:
            errors.append(ValidationErrorDetail(
                code="INVALID_CONFIG_TYPE",
                message=f"Configuration field '{field_name}' for node '{node_id}' must be of type '{field_type}'.",
                field=f"{field_prefix}.{field_name}",
            ))
            continue

        if "enum" in field_rules and value not in field_rules["enum"]:
            allowed = ", ".join(sorted(field_rules["enum"]))
            errors.append(ValidationErrorDetail(
                code="INVALID_CONFIG_VALUE",
                message=f"Configuration field '{field_name}' for node '{node_id}' must be one of: {allowed}.",
                field=f"{field_prefix}.{field_name}",
            ))
            continue

        if field_type == "number":
            minimum = field_rules["minimum"]
            maximum = field_rules["maximum"]
            if value < minimum:
                errors.append(ValidationErrorDetail(
                    code="CONFIG_VALUE_TOO_SMALL",
                    message=f"Configuration field '{field_name}' for node '{node_id}' must be at least {minimum}.",
                    field=f"{field_prefix}.{field_name}",
                ))
            elif value > maximum:
                errors.append(ValidationErrorDetail(
                    code="CONFIG_VALUE_TOO_LARGE",
                    message=f"Configuration field '{field_name}' for node '{node_id}' must be at most {maximum}.",
                    field=f"{field_prefix}.{field_name}",
                ))
            else:
                step = field_rules["step"]
                step_position = (value - minimum) / step
                if not math.isclose(step_position, round(step_position), abs_tol=1e-9):
                    errors.append(ValidationErrorDetail(
                        code="INVALID_CONFIG_STEP",
                        message=f"Configuration field '{field_name}' for node '{node_id}' must use increments of {step}.",
                        field=f"{field_prefix}.{field_name}",
                    ))

    return errors


def validate_execution_workflow(
    workflow: ExecutionValidationRequest,
) -> list[ValidationErrorDetail]:
    errors: list[ValidationErrorDetail] = []
    nodes_by_id: dict[str, tuple[int, str]] = {}
    duplicate_node_ids: set[str] = set()
    start_count = 0

    for index, node in enumerate(workflow.nodes):
        if node.id in nodes_by_id:
            duplicate_node_ids.add(node.id)
        else:
            nodes_by_id[node.id] = (index, node.kind)

        if node.kind == "start":
            start_count += 1

        if node.kind not in NODE_CONFIG_RULES:
            errors.append(ValidationErrorDetail(
                code="UNKNOWN_NODE_KIND",
                message=f"Node '{node.id}' uses unsupported kind '{node.kind}'.",
                field=f"nodes[{index}].kind",
            ))
            continue

        errors.extend(_validate_config(node.id, node.kind, node.config, index))

    for node_id in sorted(duplicate_node_ids):
        errors.append(ValidationErrorDetail(
            code="DUPLICATE_NODE_ID",
            message=f"Node ID '{node_id}' is duplicated.",
            field="nodes",
        ))

    if start_count != 1:
        errors.append(ValidationErrorDetail(
            code="INVALID_START_NODE_COUNT",
            message="A workflow must contain exactly one Start node.",
            field="nodes",
        ))

    connection_ids: set[str] = set()
    duplicate_connection_ids: set[str] = set()
    for index, connection in enumerate(workflow.connections):
        if connection.id in connection_ids:
            duplicate_connection_ids.add(connection.id)
        connection_ids.add(connection.id)

        source = nodes_by_id.get(connection.source)
        target = nodes_by_id.get(connection.target)
        if source is None:
            errors.append(ValidationErrorDetail(
                code="UNKNOWN_SOURCE_NODE",
                message=f"Connection '{connection.id}' references unknown source '{connection.source}'.",
                field=f"connections[{index}].source",
            ))
        if target is None:
            errors.append(ValidationErrorDetail(
                code="UNKNOWN_TARGET_NODE",
                message=f"Connection '{connection.id}' references unknown target '{connection.target}'.",
                field=f"connections[{index}].target",
            ))
        if connection.source == connection.target:
            errors.append(ValidationErrorDetail(
                code="SELF_CONNECTION",
                message=f"Connection '{connection.id}' cannot connect a node to itself.",
                field=f"connections[{index}]",
            ))

        if source is not None and source[1] in NODE_CONFIG_RULES:
            source_kind = source[1]
            if source_kind not in NODE_OUTPUT_KINDS:
                errors.append(ValidationErrorDetail(
                    code="NODE_HAS_NO_OUTPUT",
                    message=f"Node '{connection.source}' has no output handle.",
                    field=f"connections[{index}].source_handle",
                ))
            elif source_kind == "condition":
                if connection.source_handle not in CONDITION_SOURCE_HANDLES:
                    errors.append(ValidationErrorDetail(
                        code="INVALID_SOURCE_HANDLE",
                        message=f"Condition node '{connection.source}' requires a 'yes' or 'no' source handle.",
                        field=f"connections[{index}].source_handle",
                    ))
            elif connection.source_handle is not None:
                errors.append(ValidationErrorDetail(
                    code="INVALID_SOURCE_HANDLE",
                    message=f"Node '{connection.source}' uses an unnamed output handle.",
                    field=f"connections[{index}].source_handle",
                ))

        if (
            target is not None
            and target[1] in NODE_CONFIG_RULES
            and target[1] not in NODE_INPUT_KINDS
        ):
            errors.append(ValidationErrorDetail(
                code="NODE_HAS_NO_INPUT",
                message=f"Node '{connection.target}' has no input handle.",
                field=f"connections[{index}].target",
            ))

    for connection_id in sorted(duplicate_connection_ids):
        errors.append(ValidationErrorDetail(
            code="DUPLICATE_CONNECTION_ID",
            message=f"Connection ID '{connection_id}' is duplicated.",
            field="connections",
        ))

    return errors
