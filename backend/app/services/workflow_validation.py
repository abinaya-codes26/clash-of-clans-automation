from collections import defaultdict, deque

from app.schemas.nodes import NodeCatalogItem
from app.schemas.workflow import ValidationErrorDetail, WorkflowGraph
from app.services.node_catalog import get_node_catalog


def validate_node_config(
    node_id: str,
    node_type: str,
    config: dict,
    catalog_item: NodeCatalogItem,
) -> list[ValidationErrorDetail]:
    errors: list[ValidationErrorDetail] = []
    rules = catalog_item.config

    for field_name in rules.get("required", []):
        if field_name not in config:
            errors.append(ValidationErrorDetail(
                code="MISSING_CONFIG_FIELD",
                message=f"Node '{node_id}' of type '{node_type}' requires configuration field '{field_name}'.",
                field=f"nodes.config.{field_name}",
            ))

    properties = rules.get("properties", {})
    for field_name, value in config.items():
        if field_name not in properties:
            errors.append(ValidationErrorDetail(
                code="UNKNOWN_CONFIG_FIELD",
                message=f"Node '{node_id}' of type '{node_type}' has unknown configuration field '{field_name}'.",
                field=f"nodes.config.{field_name}",
            ))
            continue

        field_rules = properties[field_name]
        field_type = field_rules.get("type")
        valid_type = True

        if field_type == "string":
            valid_type = isinstance(value, str)
        elif field_type == "integer":
            valid_type = isinstance(value, int) and not isinstance(value, bool)
        elif field_type == "number":
            valid_type = isinstance(value, (int, float)) and not isinstance(value, bool)
        elif field_type == "boolean":
            valid_type = isinstance(value, bool)

        if not valid_type:
            errors.append(ValidationErrorDetail(
                code="INVALID_CONFIG_TYPE",
                message=f"Configuration field '{field_name}' for node '{node_id}' must be of type '{field_type}'.",
                field=f"nodes.config.{field_name}",
            ))
            continue

        if field_type == "string" and "minLength" in field_rules:
            if len(value) < field_rules["minLength"]:
                errors.append(ValidationErrorDetail(
                    code="INVALID_CONFIG_VALUE",
                    message=f"Configuration field '{field_name}' for node '{node_id}' is shorter than allowed.",
                    field=f"nodes.config.{field_name}",
                ))

        if field_type in {"integer", "number"}:
            if "minimum" in field_rules and value < field_rules["minimum"]:
                errors.append(ValidationErrorDetail(
                    code="CONFIG_VALUE_TOO_SMALL",
                    message=f"Configuration field '{field_name}' for node '{node_id}' must be at least {field_rules['minimum']}.",
                    field=f"nodes.config.{field_name}",
                ))
            if "maximum" in field_rules and value > field_rules["maximum"]:
                errors.append(ValidationErrorDetail(
                    code="CONFIG_VALUE_TOO_LARGE",
                    message=f"Configuration field '{field_name}' for node '{node_id}' must be at most {field_rules['maximum']}.",
                    field=f"nodes.config.{field_name}",
                ))

        if "enum" in field_rules and value not in field_rules["enum"]:
            allowed = ", ".join(str(option) for option in field_rules["enum"])
            errors.append(ValidationErrorDetail(
                code="INVALID_CONFIG_VALUE",
                message=f"Configuration field '{field_name}' for node '{node_id}' must be one of: {allowed}.",
                field=f"nodes.config.{field_name}",
            ))

    if node_type == "search_match":
        town_hall_min = config.get("town_hall_min")
        town_hall_max = config.get("town_hall_max")
        if (
            isinstance(town_hall_min, int)
            and not isinstance(town_hall_min, bool)
            and isinstance(town_hall_max, int)
            and not isinstance(town_hall_max, bool)
            and town_hall_min > town_hall_max
        ):
            errors.append(ValidationErrorDetail(
                code="INVALID_CONFIG_VALUE",
                message=f"Search Match node '{node_id}' has town_hall_min greater than town_hall_max.",
                field="nodes.config.town_hall_min",
            ))

    return errors


def validate_workflow(workflow: WorkflowGraph) -> list[ValidationErrorDetail]:
    errors: list[ValidationErrorDetail] = []
    catalog: dict[str, NodeCatalogItem] = {
        item.type: item for item in get_node_catalog()
    }

    if not workflow.nodes:
        errors.append(ValidationErrorDetail(
            code="NO_NODES", message="Workflow must contain at least one node.", field="nodes"
        ))
        return errors

    node_ids: set[str] = set()
    node_types: dict[str, str] = {}
    duplicate_ids: set[str] = set()

    for index, node in enumerate(workflow.nodes):
        if node.id in node_ids:
            duplicate_ids.add(node.id)
        node_ids.add(node.id)
        node_types[node.id] = node.type

        if node.type not in catalog:
            errors.append(ValidationErrorDetail(
                code="UNKNOWN_NODE_TYPE",
                message=f"Node '{node.id}' uses unknown type '{node.type}'.",
                field=f"nodes[{index}]"
            ))
        else:
            errors.extend(validate_node_config(
                node.id,
                node.type,
                node.config,
                catalog[node.type],
            ))

    for node_id in sorted(duplicate_ids):
        errors.append(ValidationErrorDetail(
            code="DUPLICATE_NODE_ID",
            message=f"Node ID '{node_id}' is duplicated.",
            field="nodes"
        ))

    start_nodes = [
        node.id for node in workflow.nodes
        if node.type in {"start", "manual_start", "scheduled"}
    ]
    stop_nodes = [node.id for node in workflow.nodes if node.type == "stop"]

    if len(start_nodes) == 0:
        errors.append(ValidationErrorDetail(
            code="START_NODE_MISSING", message="Workflow must contain a start node.", field="nodes"
        ))
    elif len(start_nodes) > 1:
        errors.append(ValidationErrorDetail(
            code="MULTIPLE_START_NODES", message="Workflow must contain exactly one start node.", field="nodes"
        ))

    connection_ids: set[str] = set()
    duplicate_connection_ids: set[str] = set()
    adjacency: dict[str, list[str]] = defaultdict(list)
    indegree: dict[str, int] = {node_id: 0 for node_id in node_ids}
    nodes_by_id = {node.id: node for node in workflow.nodes}
    branch_connections: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))

    for index, connection in enumerate(workflow.connections):
        if connection.id in connection_ids:
            duplicate_connection_ids.add(connection.id)
        connection_ids.add(connection.id)

        if connection.source not in node_ids:
            errors.append(ValidationErrorDetail(
                code="UNKNOWN_SOURCE_NODE",
                message=f"Connection '{connection.id}' references unknown source '{connection.source}'.",
                field=f"connections[{index}].source"
            ))
        if connection.target not in node_ids:
            errors.append(ValidationErrorDetail(
                code="UNKNOWN_TARGET_NODE",
                message=f"Connection '{connection.id}' references unknown target '{connection.target}'.",
                field=f"connections[{index}].target"
            ))

        if connection.source in node_ids:
            source_node = nodes_by_id[connection.source]
            if source_node.type in catalog:
                output_ids = {port.id for port in catalog[source_node.type].outputs}
                if connection.source_port is not None and connection.source_port not in output_ids:
                    errors.append(ValidationErrorDetail(
                        code="UNKNOWN_SOURCE_PORT",
                        message=f"Node '{connection.source}' has no output port '{connection.source_port}'.",
                        field=f"connections[{index}].source_port",
                    ))

        if connection.target in node_ids:
            target_node = nodes_by_id[connection.target]
            if target_node.type in catalog:
                input_ids = {port.id for port in catalog[target_node.type].inputs}
                if connection.target_port is not None and connection.target_port not in input_ids:
                    errors.append(ValidationErrorDetail(
                        code="UNKNOWN_TARGET_PORT",
                        message=f"Node '{connection.target}' has no input port '{connection.target_port}'.",
                        field=f"connections[{index}].target_port",
                    ))

        if connection.source in node_ids:
            source_node = nodes_by_id[connection.source]
            if source_node.type in {"army_ready", "condition", "loot_condition", "loop"}:
                branch_connections[connection.source][connection.source_port or ""].append(connection.id)

        if connection.source == connection.target:
            errors.append(ValidationErrorDetail(
                code="SELF_CONNECTION",
                message=f"Connection '{connection.id}' connects a node to itself.",
                field=f"connections[{index}]"
            ))

        if connection.source in node_ids and connection.target in node_ids:
            adjacency[connection.source].append(connection.target)
            indegree[connection.target] = indegree.get(connection.target, 0) + 1

    for connection_id in sorted(duplicate_connection_ids):
        errors.append(ValidationErrorDetail(
            code="DUPLICATE_CONNECTION_ID",
            message=f"Connection ID '{connection_id}' is duplicated.",
            field="connections"
        ))

    branch_node_types = {"army_ready", "condition", "loot_condition", "loop"}
    for node in workflow.nodes:
        if node.type not in branch_node_types:
            continue

        connections_by_port = branch_connections[node.id]
        required_branches = (
            ("yes", "no") if node.type in {"army_ready", "condition", "loot_condition"}
            else ("loop", "exit")
        )
        for branch in required_branches:
            branch_ids = connections_by_port.get(branch, [])
            if len(branch_ids) == 0:
                errors.append(ValidationErrorDetail(
                    code="MISSING_BRANCH_CONNECTION",
                    message=f"{node.type} node '{node.id}' must have exactly one outgoing '{branch.upper()}' branch connection.",
                    field="connections",
                ))
            elif len(branch_ids) > 1:
                errors.append(ValidationErrorDetail(
                    code="DUPLICATE_BRANCH_CONNECTION",
                    message=f"{node.type} node '{node.id}' has more than one outgoing '{branch.upper()}' branch connection.",
                    field="connections",
                ))

        if node.type == "loop":
            loop_connections = connections_by_port.get("loop", [])
            exit_connections = connections_by_port.get("exit", [])

            loop_connection = None
            if len(loop_connections) == 1:
                loop_connection = next(
                    (item for item in workflow.connections if item.id == loop_connections[0]),
                    None,
                )

            exit_connection = None
            if len(exit_connections) == 1:
                exit_connection = next(
                    (item for item in workflow.connections if item.id == exit_connections[0]),
                    None,
                )

            if loop_connection is not None:
                target_node = nodes_by_id.get(loop_connection.target)
                if target_node is None:
                    pass
                elif target_node.type in {"loop", "stop"}:
                    errors.append(ValidationErrorDetail(
                        code="INVALID_LOOP_TARGET",
                        message=f"Loop node '{node.id}' LOOP branch cannot target Loop or Stop node '{loop_connection.target}'.",
                        field="connections",
                    ))
                else:
                    body_nodes: set[str] = set()
                    queue = deque([loop_connection.target])
                    while queue:
                        body_node_id = queue.popleft()
                        if body_node_id in body_nodes or body_node_id == node.id:
                            continue
                        body_nodes.add(body_node_id)

                        for next_connection in workflow.connections:
                            if next_connection.source != body_node_id:
                                continue
                            if next_connection.target == node.id:
                                continue
                            if next_connection.source_port == "exit" and next_connection.source == body_node_id:
                                continue
                            if next_connection.target in nodes_by_id:
                                queue.append(next_connection.target)

                    loop_return_connections = [
                        item for item in workflow.connections
                        if item.target == node.id
                        and item.source in body_nodes
                        and item.source != node.id
                    ]

                    if len(loop_return_connections) == 0:
                        errors.append(ValidationErrorDetail(
                            code="MISSING_LOOP_RETURN",
                            message=f"Loop node '{node.id}' LOOP branch requires a loop-body return connection back to '{node.id}'.",
                            field="connections",
                        ))
                    elif len(loop_return_connections) > 1:
                        errors.append(ValidationErrorDetail(
                            code="DUPLICATE_LOOP_RETURN",
                            message=f"Loop node '{node.id}' has more than one loop-body return connection.",
                            field="connections",
                        ))

            if exit_connection is not None:
                target_node = nodes_by_id.get(exit_connection.target)
                if exit_connection.target == node.id:
                    errors.append(ValidationErrorDetail(
                        code="INVALID_LOOP_TARGET",
                        message=f"Loop node '{node.id}' EXIT branch cannot re-enter the same Loop node.",
                        field="connections",
                    ))
                elif target_node is not None and loop_connection is not None:
                    body_nodes = set()
                    queue = deque([loop_connection.target])
                    while queue:
                        body_node_id = queue.popleft()
                        if body_node_id in body_nodes or body_node_id == node.id:
                            continue
                        body_nodes.add(body_node_id)
                        for next_connection in workflow.connections:
                            if next_connection.source == body_node_id:
                                if next_connection.target in nodes_by_id:
                                    queue.append(next_connection.target)
                    if exit_connection.target in body_nodes:
                        errors.append(ValidationErrorDetail(
                            code="INVALID_LOOP_TARGET",
                            message=f"Loop node '{node.id}' EXIT branch cannot re-enter the loop body through '{exit_connection.target}'.",
                            field="connections",
                        ))

        for port_name, branch_ids in connections_by_port.items():
            allowed_ports = (
                {"yes", "no"} if node.type in {"army_ready", "condition", "loot_condition"}
                else {"loop", "exit"}
            )
            if port_name not in allowed_ports:
                branch_names = " or ".join(repr(name) for name in sorted(allowed_ports))
                errors.append(ValidationErrorDetail(
                    code="INVALID_BRANCH_CONNECTION",
                    message=f"{node.type} node '{node.id}' cannot use source port '{port_name or '(missing)'}'; expected {branch_names}.",
                    field="connections",
                ))

    if start_nodes and len(start_nodes) == 1:
        start_id = start_nodes[0]
        if indegree.get(start_id, 0) != 0:
            errors.append(ValidationErrorDetail(
                code="START_NODE_HAS_INPUT",
                message="The start node cannot have incoming connections.",
                field="connections"
            ))

    for node_id in stop_nodes:
        outgoing = adjacency.get(node_id, [])
        if outgoing:
            errors.append(ValidationErrorDetail(
                code="STOP_NODE_HAS_OUTPUT",
                message=f"Stop node '{node_id}' cannot have outgoing connections.",
                field="connections"
            ))

    if len(node_ids) > 0:
        acyclic_adjacency = defaultdict(list)
        acyclic_indegree = {node_id: 0 for node_id in node_ids}
        verified_loop_return_edges: set[tuple[str, str]] = set()

        for loop_node in workflow.nodes:
            if loop_node.type != "loop":
                continue

            loop_connections = branch_connections[loop_node.id].get("loop", [])
            if len(loop_connections) != 1:
                continue

            loop_connection = next(
                (item for item in workflow.connections if item.id == loop_connections[0]),
                None,
            )
            if loop_connection is None:
                continue

            body_nodes: set[str] = set()
            queue = deque([loop_connection.target])
            while queue:
                body_node_id = queue.popleft()
                if body_node_id in body_nodes or body_node_id == loop_node.id:
                    continue
                body_nodes.add(body_node_id)
                for next_connection in workflow.connections:
                    if next_connection.source != body_node_id:
                        continue
                    if next_connection.target == loop_node.id:
                        continue
                    if next_connection.target in nodes_by_id:
                        queue.append(next_connection.target)

            for return_connection in workflow.connections:
                if (
                    return_connection.target == loop_node.id
                    and return_connection.source in body_nodes
                    and return_connection.source != loop_node.id
                ):
                    verified_loop_return_edges.add((return_connection.source, loop_node.id))

        for source_id, target_ids in adjacency.items():
            for target_id in target_ids:
                if (source_id, target_id) not in verified_loop_return_edges:
                    acyclic_adjacency[source_id].append(target_id)
                    acyclic_indegree[target_id] += 1

        queue = deque([node_id for node_id in node_ids if acyclic_indegree[node_id] == 0])
        visited_count = 0
        while queue:
            node_id = queue.popleft()
            visited_count += 1
            for target_id in acyclic_adjacency.get(node_id, []):
                acyclic_indegree[target_id] -= 1
                if acyclic_indegree[target_id] == 0:
                    queue.append(target_id)

        if visited_count != len(node_ids):
            errors.append(ValidationErrorDetail(
                code="CYCLE_DETECTED",
                message="Workflow connections contain a cycle.",
                field="connections"
            ))

    if start_nodes:
        reachable: set[str] = set()
        queue = deque(start_nodes)
        while queue:
            node_id = queue.popleft()
            if node_id in reachable:
                continue
            reachable.add(node_id)
            queue.extend(adjacency.get(node_id, []))

        for node_id in sorted(node_ids - reachable):
            errors.append(ValidationErrorDetail(
                code="DISCONNECTED_NODE",
                message=f"Node '{node_id}' is not reachable from the start node.",
                field="nodes"
            ))

    return errors
