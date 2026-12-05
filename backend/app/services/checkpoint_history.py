from app.errors.checkpoint_errors import (
    checkpoint_history_error,
)
from app.repositories.checkpoint_repository import (
    CheckpointRepository,
    CheckpointRepositoryStatus,
)
from app.schemas.checkpoint import (
    CheckpointAppendRequest,
    CheckpointAppendResult,
    CheckpointEvent,
    CheckpointEventDraft,
    ExecutionProgressPointer,
    RecoveryPosition,
)
from app.schemas.workflow import WorkflowGraph
from app.services.checkpoint_state import transition_checkpoint
from app.services.node_catalog import get_node_catalog


def _workflow_position_key(
    event: CheckpointEvent | CheckpointEventDraft,
) -> tuple[str, int, str, str | None, int | None, str | None, str | None, str | None]:
    return (
        event.execution_id,
        event.step_sequence,
        event.node_id,
        event.loop_node_id,
        event.loop_iteration,
        event.branch_source_port,
        event.branch_target_port,
        event.branch_context,
    )


def _is_same_workflow_position(
    left: CheckpointEvent | None,
    event: CheckpointEventDraft,
) -> bool:
    return left is not None and _workflow_position_key(left) == _workflow_position_key(event)


def _loop_body_nodes(workflow: WorkflowGraph, loop_node_id: str) -> set[str]:
    loop_edges = [
        connection for connection in workflow.connections
        if connection.source == loop_node_id and connection.source_port == "loop"
    ]
    body_nodes: set[str] = set()
    pending = [edge.target for edge in loop_edges]
    while pending:
        current_node_id = pending.pop()
        if current_node_id == loop_node_id or current_node_id in body_nodes:
            continue
        body_nodes.add(current_node_id)
        pending.extend(
            connection.target
            for connection in workflow.connections
            if connection.source == current_node_id
            and connection.source_port != "exit"
            and connection.target != loop_node_id
        )
    return body_nodes


def validate_checkpoint_history(
    events: list[CheckpointEvent],
    execution_id: str | None = None,
) -> None:
    previous_event_id: str | None = None
    previous_event_sequence = 0
    checkpoint_ids: set[str] = set()
    latest_by_position: dict[tuple, CheckpointEvent] = {}

    for event in sorted(events, key=lambda item: item.event_sequence):
        if event.checkpoint_id in checkpoint_ids:
            raise checkpoint_history_error(
                "DUPLICATE_CHECKPOINT_ID",
                "Checkpoint history contains duplicate checkpoint_id values.",
                "checkpoint_id",
            )
        checkpoint_ids.add(event.checkpoint_id)

        if execution_id is not None and event.execution_id != execution_id:
            raise checkpoint_history_error(
                "MIXED_EXECUTION_HISTORY",
                "Checkpoint event belongs to a different execution.",
                "execution_id",
            )

        if event.event_sequence <= previous_event_sequence:
            raise checkpoint_history_error(
                "INVALID_EVENT_SEQUENCE",
                "Checkpoint events must have a monotonically increasing event_sequence.",
                "event_sequence",
            )
        if event.previous_event_id != previous_event_id:
            raise checkpoint_history_error(
                "INVALID_PREVIOUS_EVENT",
                "Checkpoint event does not reference the previous global event.",
                "previous_event_id",
            )

        position_key = _workflow_position_key(event)
        previous_status_event = latest_by_position.get(position_key)
        expected_status_event_id = (
            previous_status_event.checkpoint_id
            if previous_status_event is not None
            else None
        )
        if event.previous_status_event_id != expected_status_event_id:
            raise checkpoint_history_error(
                "INVALID_PREVIOUS_STATUS_EVENT",
                "previous_status_event_id must reference the latest status event for this workflow position.",
                "previous_status_event_id",
            )

        latest_by_position[position_key] = event
        previous_event_id = event.checkpoint_id
        previous_event_sequence = event.event_sequence


def validate_progress_pointer(
    pointer: ExecutionProgressPointer,
    latest_event: CheckpointEvent | None,
    execution_id: str | None = None,
    history: list[CheckpointEvent] | None = None,
) -> None:
    if execution_id is not None and pointer.execution_id != execution_id:
        raise checkpoint_history_error(
            "POINTER_EXECUTION_MISMATCH",
            "Execution progress pointer belongs to a different execution.",
            "execution_id",
        )
    if history is not None:
        if any(event.execution_id != pointer.execution_id for event in history):
            raise checkpoint_history_error(
                "MIXED_EXECUTION_HISTORY",
                "Checkpoint history contains an event from a different execution.",
                "execution_id",
            )
        history_latest = max(history, key=lambda item: item.event_sequence, default=None)
        if history_latest != latest_event:
            raise checkpoint_history_error(
                "CHECKPOINT_HISTORY_MISMATCH",
                "Latest checkpoint event does not match the committed execution history.",
                "checkpoint",
            )
    if latest_event is None:
        if pointer.current_checkpoint_id is not None:
            raise checkpoint_history_error(
                "PROGRESS_POINTER_MISMATCH",
                "Execution progress points to a checkpoint but no checkpoint history exists.",
                "current_checkpoint_id",
            )
        if pointer.last_committed_checkpoint_id is not None:
            raise checkpoint_history_error(
                "PROGRESS_POINTER_MISMATCH",
                "Execution progress points to a committed checkpoint but no checkpoint history exists.",
                "last_committed_checkpoint_id",
            )
        if pointer.current_step_sequence != 0:
            raise checkpoint_history_error(
                "PROGRESS_POINTER_MISMATCH",
                "current_step_sequence must be zero when no checkpoint events are committed.",
                "current_step_sequence",
            )
        return

    if latest_event.execution_id != pointer.execution_id:
        raise checkpoint_history_error(
            "PROGRESS_POINTER_MISMATCH",
            "Latest checkpoint event belongs to a different execution.",
            "execution_id",
        )
    committed_ids = {
        event.checkpoint_id
        for event in (history or [latest_event])
        if event.execution_id == pointer.execution_id
    }
    for field_name, checkpoint_id in (
        ("current_checkpoint_id", pointer.current_checkpoint_id),
        ("last_committed_checkpoint_id", pointer.last_committed_checkpoint_id),
    ):
        if checkpoint_id is not None and checkpoint_id not in committed_ids:
            raise checkpoint_history_error(
                "PROGRESS_POINTER_MISMATCH",
                f"{field_name} does not reference a committed checkpoint in this execution.",
                field_name,
            )
    if pointer.current_checkpoint_id != latest_event.checkpoint_id:
        raise checkpoint_history_error(
            "PROGRESS_POINTER_MISMATCH",
            "current_checkpoint_id does not reference the latest committed checkpoint event.",
            "current_checkpoint_id",
        )
    if pointer.last_committed_checkpoint_id != latest_event.checkpoint_id:
        raise checkpoint_history_error(
            "PROGRESS_POINTER_MISMATCH",
            "last_committed_checkpoint_id does not reference the latest committed checkpoint event.",
            "last_committed_checkpoint_id",
        )
    if pointer.current_step_sequence != latest_event.step_sequence:
        raise checkpoint_history_error(
            "PROGRESS_POINTER_MISMATCH",
            "current_step_sequence does not match the latest checkpoint event.",
            "current_step_sequence",
        )
    if pointer.next_node_id != latest_event.next_node_id:
        raise checkpoint_history_error(
            "PROGRESS_POINTER_MISMATCH",
            "next_node_id does not match the latest checkpoint event.",
            "next_node_id",
        )


def _validate_workflow_position(
    event: CheckpointEventDraft,
    workflow: WorkflowGraph,
) -> None:
    nodes = {node.id: node for node in workflow.nodes}
    if event.node_id not in nodes:
        raise checkpoint_history_error(
            "UNKNOWN_WORKFLOW_POSITION",
            f"Checkpoint node '{event.node_id}' does not exist in the workflow snapshot.",
            "node_id",
        )

    if event.next_node_id is not None:
        if event.next_node_id not in nodes:
            raise checkpoint_history_error(
                "INVALID_NEXT_NODE",
                f"Next node '{event.next_node_id}' does not exist in the workflow snapshot.",
                "next_node_id",
            )

        direct_connection = any(
            connection.source == event.node_id
            and connection.target == event.next_node_id
            and (event.branch_source_port is None or connection.source_port == event.branch_source_port)
            and (event.branch_target_port is None or connection.target_port == event.branch_target_port)
            for connection in workflow.connections
        )
        is_recovery_redirect = (
            event.recovery_position is not None
            and event.recovery_target_node_id == event.next_node_id
        )
        if not direct_connection and not is_recovery_redirect:
            raise checkpoint_history_error(
                "INVALID_NEXT_NODE_CONNECTION",
                "next_node_id is not a valid direct successor for the checkpoint node.",
                "next_node_id",
            )

    if (event.loop_node_id is None) != (event.loop_iteration is None):
        raise checkpoint_history_error(
            "INVALID_LOOP_POSITION",
            "Loop workflow positions require both loop_node_id and loop_iteration.",
            "loop_node_id",
        )

    loop_nodes = {
        node.id: node for node in workflow.nodes if node.type == "loop"
    }
    loop_body_nodes = {
        loop_id: _loop_body_nodes(workflow, loop_id)
        for loop_id in loop_nodes
    }

    if event.node_id in {
        node_id for body in loop_body_nodes.values() for node_id in body
    } and event.loop_node_id is None:
        raise checkpoint_history_error(
            "INVALID_LOOP_BODY_POSITION",
            "Loop body positions must identify their Loop node and iteration.",
            "loop_node_id",
        )

    if event.loop_node_id is not None:
        loop_node = nodes.get(event.loop_node_id)
        if loop_node is None or loop_node.type != "loop":
            raise checkpoint_history_error(
                "INVALID_LOOP_POSITION",
                f"Loop node '{event.loop_node_id}' is not a valid Loop node.",
                "loop_node_id",
            )
        if event.loop_iteration is None:
            raise checkpoint_history_error(
                "INVALID_LOOP_POSITION",
                "A loop workflow position requires loop_iteration.",
                "loop_iteration",
            )
        if event.node_id != event.loop_node_id and event.node_id not in loop_body_nodes[event.loop_node_id]:
            raise checkpoint_history_error(
                "INVALID_LOOP_BODY_POSITION",
                "Checkpoint node is not in the identified Loop body.",
                "loop_node_id",
            )

        maximum_iterations = loop_node.config.get("maximum_iterations")
        if isinstance(maximum_iterations, int) and event.loop_iteration > maximum_iterations:
            raise checkpoint_history_error(
                "LOOP_ITERATION_LIMIT_EXCEEDED",
                "Loop iteration exceeds the workflow Loop configuration.",
                "loop_iteration",
            )

    catalog = {item.type: item for item in get_node_catalog()}
    node = nodes[event.node_id]
    if node.type in catalog:
        output_ids = {port.id for port in catalog[node.type].outputs}
        if event.branch_source_port is not None and event.branch_source_port not in output_ids:
            raise checkpoint_history_error(
                "INVALID_BRANCH_SOURCE_PORT",
                f"Node '{event.node_id}' has no output port '{event.branch_source_port}'.",
                "branch_source_port",
            )

        target_node = nodes.get(event.next_node_id) if event.next_node_id is not None else None
        target_catalog = catalog.get(target_node.type) if target_node is not None else None
        input_ids = {port.id for port in target_catalog.inputs} if target_catalog is not None else set()
        if event.branch_target_port is not None and event.branch_target_port not in input_ids:
            raise checkpoint_history_error(
                "INVALID_BRANCH_TARGET_PORT",
                f"Next node '{event.next_node_id}' has no input port '{event.branch_target_port}'.",
                "branch_target_port",
            )


def validate_recovery_event(
    event: CheckpointEventDraft,
    workflow: WorkflowGraph,
    history: list[CheckpointEvent] | None = None,
) -> None:
    if event.recovery_position is None:
        if (
            event.recovery_reason is not None
            or event.recovery_target_node_id is not None
            or event.recovery_loop_iteration is not None
            or event.recovery_branch_context is not None
            or event.recovery_from_checkpoint_id is not None
            or event.recovery_decision_required
        ):
            raise checkpoint_history_error(
                "INVALID_RECOVERY_POSITION",
                "Recovery metadata requires an explicit recovery_position.",
                "recovery_position",
            )
        return

    if event.recovery_reason is None:
        raise checkpoint_history_error(
            "INVALID_RECOVERY_REASON",
            "A recovery_position requires a recovery_reason.",
            "recovery_reason",
        )

    nodes = {node.id: node for node in workflow.nodes}
    target_required = event.recovery_position in {
        RecoveryPosition.RESTART_NODE,
        RecoveryPosition.RETURN_TO_LOOP_NODE,
        RecoveryPosition.EXIT_LOOP,
        RecoveryPosition.SELECT_BRANCH,
    }
    if target_required:
        if event.recovery_target_node_id is None:
            raise checkpoint_history_error(
                "RECOVERY_TARGET_REQUIRED",
                "This recovery position requires recovery_target_node_id.",
                "recovery_target_node_id",
            )
    if event.recovery_target_node_id is not None:
        if event.recovery_target_node_id not in nodes:
            raise checkpoint_history_error(
                "INVALID_RECOVERY_TARGET",
                "Recovery target node does not exist in the workflow snapshot.",
                "recovery_target_node_id",
            )
        if event.recovery_target_node_id != event.next_node_id:
            raise checkpoint_history_error(
                "RECOVERY_TARGET_MISMATCH",
                "Recovery target node must match next_node_id.",
                "recovery_target_node_id",
            )

    if event.recovery_from_checkpoint_id is not None:
        history = history or []
        source_event = next(
            (item for item in history if item.checkpoint_id == event.recovery_from_checkpoint_id),
            None,
        )
        if source_event is None:
            raise checkpoint_history_error(
                "INVALID_RECOVERY_SOURCE",
                "Recovery source checkpoint does not exist in execution history.",
                "recovery_from_checkpoint_id",
            )
        if source_event.execution_id != event.execution_id:
            raise checkpoint_history_error(
                "INVALID_RECOVERY_SOURCE",
                "Recovery source checkpoint belongs to a different execution.",
                "recovery_from_checkpoint_id",
            )

    if event.recovery_position == RecoveryPosition.RETURN_TO_LOOP_NODE:
        target = nodes[event.recovery_target_node_id]
        if target.type != "loop" or event.recovery_loop_iteration is None:
            raise checkpoint_history_error(
                "INVALID_RECOVERY_LOOP_POSITION",
                "Returning to a Loop requires a Loop target and recovery_loop_iteration.",
                "recovery_loop_iteration",
            )
        if (
            event.loop_node_id != target.id
            or event.loop_iteration != event.recovery_loop_iteration
        ):
            raise checkpoint_history_error(
                "RECOVERY_LOOP_POSITION_MISMATCH",
                "Recovery Loop metadata must match the event's Loop context.",
                "recovery_loop_iteration",
            )

    if event.recovery_loop_iteration is not None:
        loop_node_id = (
            event.recovery_target_node_id
            if event.recovery_position == RecoveryPosition.RETURN_TO_LOOP_NODE
            else event.loop_node_id
        )
        loop_node = nodes.get(loop_node_id) if loop_node_id is not None else None
        if loop_node is None or loop_node.type != "loop":
            raise checkpoint_history_error(
                "INVALID_RECOVERY_LOOP_POSITION",
                "recovery_loop_iteration requires a valid Loop context.",
                "recovery_loop_iteration",
            )
        maximum_iterations = loop_node.config.get("maximum_iterations")
        if (
            isinstance(maximum_iterations, int)
            and event.recovery_loop_iteration > maximum_iterations
        ):
            raise checkpoint_history_error(
                "RECOVERY_LOOP_ITERATION_LIMIT_EXCEEDED",
                "Recovery loop iteration exceeds validated maximum_iterations.",
                "recovery_loop_iteration",
            )

    if event.recovery_position == RecoveryPosition.SELECT_BRANCH:
        if event.recovery_branch_context is None:
            raise checkpoint_history_error(
                "RECOVERY_BRANCH_CONTEXT_REQUIRED",
                "Selecting a recovery branch requires recovery_branch_context.",
                "recovery_branch_context",
            )
        if event.branch_source_port != event.recovery_branch_context:
            raise checkpoint_history_error(
                "INVALID_RECOVERY_BRANCH_CONTEXT",
                "Recovery branch context must match the event's selected source port.",
                "recovery_branch_context",
            )
        source_node = nodes.get(event.node_id)
        if source_node is None:
            raise checkpoint_history_error(
                "INVALID_RECOVERY_BRANCH_CONTEXT",
                "Recovery branch node does not exist in the workflow snapshot.",
                "node_id",
            )
        catalog = {item.type: item for item in get_node_catalog()}
        source_catalog = catalog.get(source_node.type)
        output_ids = (
            {port.id for port in source_catalog.outputs}
            if source_catalog is not None
            else set()
        )
        if event.recovery_branch_context not in output_ids:
            raise checkpoint_history_error(
                "INVALID_RECOVERY_BRANCH_CONTEXT",
                "Recovery branch context is not an output port of the recovery node.",
                "recovery_branch_context",
            )
        if event.next_node_id is None or not any(
            connection.source == event.node_id
            and connection.target == event.next_node_id
            and connection.source_port == event.recovery_branch_context
            for connection in workflow.connections
        ):
            raise checkpoint_history_error(
                "INVALID_RECOVERY_BRANCH_CONTEXT",
                "Recovery branch context does not resolve to the selected next node.",
                "recovery_branch_context",
            )
    elif event.recovery_branch_context is not None:
        raise checkpoint_history_error(
            "INVALID_RECOVERY_BRANCH_CONTEXT",
            "Recovery branch context is only valid for SELECT_BRANCH recovery.",
            "recovery_branch_context",
        )

    if event.recovery_position == RecoveryPosition.EXIT_LOOP:
        loop_node_id = event.loop_node_id
        loop_node = nodes.get(loop_node_id) if loop_node_id is not None else None
        if (
            loop_node is None
            or loop_node.type != "loop"
            or event.node_id != loop_node_id
            or event.branch_source_port != "exit"
        ):
            raise checkpoint_history_error(
                "INVALID_RECOVERY_LOOP_EXIT",
                "EXIT_LOOP recovery must originate from the Loop's EXIT branch.",
                "recovery_position",
            )
        if event.next_node_id in _loop_body_nodes(workflow, loop_node_id):
            raise checkpoint_history_error(
                "INVALID_RECOVERY_LOOP_EXIT",
                "EXIT_LOOP recovery target must be outside the Loop body.",
                "recovery_target_node_id",
            )
        if not any(
            connection.source == loop_node_id
            and connection.source_port == "exit"
            and connection.target == event.next_node_id
            for connection in workflow.connections
        ):
            raise checkpoint_history_error(
                "INVALID_RECOVERY_LOOP_EXIT",
                "EXIT_LOOP recovery target must match the validated EXIT successor.",
                "recovery_target_node_id",
            )


def validate_checkpoint_append(
    request: CheckpointAppendRequest,
    workflow: WorkflowGraph,
    progress: ExecutionProgressPointer,
    latest_event: CheckpointEvent | None,
    latest_position_event: CheckpointEvent | None,
    previous_loop_event: CheckpointEvent | None = None,
    history: list[CheckpointEvent] | None = None,
) -> None:
    event = request.event

    if latest_position_event is not None and latest_position_event.execution_id != event.execution_id:
        raise checkpoint_history_error(
            "MIXED_EXECUTION_POSITION",
            "Workflow-position event belongs to a different execution.",
            "execution_id",
        )
    if previous_loop_event is not None and previous_loop_event.execution_id != event.execution_id:
        raise checkpoint_history_error(
            "MIXED_EXECUTION_LOOP",
            "Loop event belongs to a different execution.",
            "execution_id",
        )
    history = history or []
    if history:
        latest_history_event = max(
            history,
            key=lambda item: item.event_sequence,
        )
        if latest_event != latest_history_event:
            raise checkpoint_history_error(
                "CHECKPOINT_HISTORY_MISMATCH",
                "Latest checkpoint event does not match the supplied execution history.",
                "previous_event_id",
            )
        expected_position_event = max(
            (
                item for item in history
                if _workflow_position_key(item) == _workflow_position_key(event)
            ),
            key=lambda item: item.event_sequence,
            default=None,
        )
        if latest_position_event != expected_position_event:
            raise checkpoint_history_error(
                "CHECKPOINT_POSITION_HISTORY_MISMATCH",
                "Latest workflow-position event does not match the supplied history.",
                "previous_status_event_id",
            )
        if event.loop_node_id is not None and event.node_id == event.loop_node_id:
            expected_loop_event = max(
                (
                    item for item in history
                    if item.node_id == event.loop_node_id
                    and item.loop_node_id == event.loop_node_id
                ),
                key=lambda item: item.event_sequence,
                default=None,
            )
            if previous_loop_event != expected_loop_event:
                raise checkpoint_history_error(
                    "CHECKPOINT_LOOP_HISTORY_MISMATCH",
                    "Latest Loop position does not match the supplied history.",
                    "loop_iteration",
                )
    if any(item.checkpoint_id == event.checkpoint_id for item in history):
        raise checkpoint_history_error(
            "DUPLICATE_CHECKPOINT_ID",
            "checkpoint_id already exists in execution history.",
            "checkpoint_id",
        )

    validate_progress_pointer(progress, latest_event, event.execution_id, history)
    validate_recovery_event(event, workflow, history)
    _validate_workflow_position(event, workflow)

    if event.loop_node_id is not None:
        loop_node = next(
            (node for node in workflow.nodes if node.id == event.loop_node_id),
            None,
        )
        if loop_node is not None and loop_node.type == "loop":
            maximum_iterations = loop_node.config.get("maximum_iterations")
            if event.loop_iteration is None:
                raise checkpoint_history_error(
                    "INVALID_LOOP_POSITION",
                    "Loop checkpoint events require loop_iteration.",
                    "loop_iteration",
                )
            if isinstance(maximum_iterations, int) and event.loop_iteration > maximum_iterations:
                raise checkpoint_history_error(
                    "LOOP_ITERATION_LIMIT_EXCEEDED",
                    "Loop iteration exceeds validated maximum_iterations.",
                    "loop_iteration",
                )

            if (
                event.node_id == event.loop_node_id
                and event.step_sequence > progress.current_step_sequence
            ):
                if previous_loop_event is None:
                    if event.loop_iteration != 1:
                        raise checkpoint_history_error(
                            "INVALID_LOOP_REENTRY",
                            "The first Loop position must use iteration 1.",
                            "loop_iteration",
                        )
                elif (
                    previous_loop_event.loop_iteration is None
                    or event.loop_iteration != previous_loop_event.loop_iteration + 1
                ):
                    raise checkpoint_history_error(
                        "INVALID_LOOP_REENTRY",
                        "A Loop position must increment the latest Loop iteration by exactly one.",
                        "loop_iteration",
                    )

            if event.node_id == event.loop_node_id:
                if event.branch_source_port not in {"loop", "exit", None}:
                    raise checkpoint_history_error(
                        "INVALID_LOOP_BRANCH",
                        "Loop node checkpoint source ports must be loop or exit.",
                        "branch_source_port",
                    )
                if event.branch_source_port in {"loop", "exit"}:
                    expected_connection = next(
                        (
                            connection for connection in workflow.connections
                            if connection.source == event.loop_node_id
                            and connection.source_port == event.branch_source_port
                        ),
                        None,
                    )
                    if (
                        event.next_node_id is None
                        or expected_connection is None
                        or event.next_node_id != expected_connection.target
                    ):
                        raise checkpoint_history_error(
                            "INVALID_LOOP_BRANCH",
                            f"The {event.branch_source_port.upper()} branch must resolve to its validated successor.",
                            "next_node_id",
                        )
                    if event.branch_source_port == "loop":
                        loop_body_nodes = _loop_body_nodes(
                            workflow,
                            event.loop_node_id,
                        )
                        target_node = next(
                            (
                                node for node in workflow.nodes
                                if node.id == event.next_node_id
                            ),
                            None,
                        )
                        if (
                            target_node is None
                            or target_node.type in {"loop", "stop"}
                            or event.next_node_id not in loop_body_nodes
                        ):
                            raise checkpoint_history_error(
                                "INVALID_LOOP_BRANCH",
                                "The LOOP branch must target a valid node inside the Loop body.",
                                "next_node_id",
                            )
                    if (
                        event.branch_source_port == "exit"
                        and event.next_node_id in _loop_body_nodes(
                            workflow,
                            event.loop_node_id,
                        )
                    ):
                        raise checkpoint_history_error(
                            "INVALID_LOOP_BRANCH",
                            "The EXIT branch must resolve outside the Loop body.",
                            "next_node_id",
                        )

    if progress.expected_version != request.expected_version:
        raise checkpoint_history_error(
            "STALE_CHECKPOINT_UPDATE",
            "Checkpoint append is based on a stale execution version.",
            "expected_version",
        )

    if event.previous_event_id is not None:
        if latest_event is None:
            raise checkpoint_history_error(
                "INVALID_PREVIOUS_EVENT",
                "The first checkpoint event cannot reference a previous event.",
                "previous_event_id",
            )
        elif event.previous_event_id != latest_event.checkpoint_id:
            raise checkpoint_history_error(
                "INVALID_PREVIOUS_EVENT",
                "previous_event_id must reference the latest global checkpoint event.",
                "previous_event_id",
            )
    elif latest_event is not None:
        raise checkpoint_history_error(
            "INVALID_PREVIOUS_EVENT",
            "A later checkpoint event must reference the previous event.",
            "previous_event_id",
        )

    same_position = _is_same_workflow_position(latest_position_event, event)

    if event.recovery_position is not None and same_position:
        raise checkpoint_history_error(
            "RECOVERY_POSITION_REUSED",
            "A recovery event must create a new workflow position rather than reuse the existing position.",
            "step_sequence",
        )

    if same_position:
        if latest_position_event is None:
            raise checkpoint_history_error(
                "INVALID_PREVIOUS_STATUS_EVENT",
                "No previous status event exists for the workflow position.",
                "previous_status_event_id",
            )
        if event.previous_status_event_id != latest_position_event.checkpoint_id:
            raise checkpoint_history_error(
                "INVALID_PREVIOUS_STATUS_EVENT",
                "previous_status_event_id must reference the latest status event for this position.",
                "previous_status_event_id",
            )
        if event.step_sequence != latest_position_event.step_sequence:
            raise checkpoint_history_error(
                "INVALID_STEP_SEQUENCE",
                "Status events for one workflow position must share step_sequence.",
                "step_sequence",
            )
        transition_checkpoint(latest_position_event.status, event.status)
    else:
        if latest_event is None:
            if event.step_sequence != 1:
                raise checkpoint_history_error(
                    "INVALID_STEP_SEQUENCE",
                    "The first workflow position must use step_sequence 1.",
                    "step_sequence",
                )
        elif event.step_sequence != progress.current_step_sequence + 1:
            raise checkpoint_history_error(
                "INVALID_STEP_SEQUENCE",
                "Advancing to a new workflow position must increase step_sequence by exactly one.",
                "step_sequence",
            )

        if event.previous_status_event_id is not None:
            raise checkpoint_history_error(
                "INVALID_PREVIOUS_STATUS_EVENT",
                "A new workflow position must not reference another position's latest status event.",
                "previous_status_event_id",
            )

        if event.recovery_position is not None:
            if event.step_sequence <= progress.current_step_sequence:
                raise checkpoint_history_error(
                    "INVALID_RECOVERY_STEP_SEQUENCE",
                    "Recovery must create a new monotonic workflow position.",
                    "step_sequence",
                )


def append_checkpoint_event(
    repository: CheckpointRepository,
    request: CheckpointAppendRequest,
    workflow: WorkflowGraph,
) -> CheckpointAppendResult:
    progress = repository.get_execution_progress(request.event.execution_id)
    if progress is None:
        raise checkpoint_history_error(
            "PROGRESS_NOT_FOUND",
            "Execution progress was not found.",
            "execution_id",
        )

    latest_event = repository.get_latest_checkpoint_event(request.event.execution_id)
    latest_position_event = repository.get_latest_event_for_workflow_position(
        request.event.execution_id,
        request.event.step_sequence,
        request.event.node_id,
        request.event.loop_node_id,
        request.event.loop_iteration,
        request.event.branch_source_port,
        request.event.branch_target_port,
        request.event.branch_context,
    )

    previous_loop_event = None
    if request.event.loop_node_id is not None and request.event.node_id == request.event.loop_node_id:
        previous_loop_event = repository.get_latest_loop_event(
            request.event.execution_id,
            request.event.loop_node_id,
        )

    history = repository.get_checkpoint_history(request.event.execution_id)
    validate_checkpoint_history(history, request.event.execution_id)
    validate_checkpoint_append(
        request,
        workflow,
        progress,
        latest_event,
        latest_position_event,
        previous_loop_event,
        history,
    )

    if latest_position_event is not None:
        transition_result = transition_checkpoint(latest_position_event.status, request.event.status)
        if not transition_result.changed:
            return CheckpointAppendResult(
                success=True,
                event=latest_position_event,
                progress=progress,
            )

    repository_result = repository.append_checkpoint_event_atomic(request)

    if repository_result.status == CheckpointRepositoryStatus.SUCCESS:
        return CheckpointAppendResult(
            success=True,
            event=repository_result.event,
            progress=repository_result.progress,
        )

    if repository_result.status in {
        CheckpointRepositoryStatus.CONFLICT,
        CheckpointRepositoryStatus.STALE,
        CheckpointRepositoryStatus.POINTER_MISMATCH,
    }:
        reloaded_progress = repository.get_execution_progress(request.event.execution_id)
        reloaded_latest_event = repository.get_latest_checkpoint_event(request.event.execution_id)
        reloaded_position_event = repository.get_latest_event_for_workflow_position(
            request.event.execution_id,
            request.event.step_sequence,
            request.event.node_id,
            request.event.loop_node_id,
            request.event.loop_iteration,
            request.event.branch_source_port,
            request.event.branch_target_port,
            request.event.branch_context,
        )
        reloaded_history = repository.get_checkpoint_history(request.event.execution_id)
        validate_checkpoint_history(reloaded_history, request.event.execution_id)

        progress_unchanged = (
            reloaded_progress is not None
            and reloaded_progress.execution_id == request.event.execution_id
            and reloaded_progress.expected_version == request.expected_version
            and (
                (
                    reloaded_latest_event is None
                    and reloaded_progress.current_checkpoint_id is None
                    and reloaded_progress.last_committed_checkpoint_id is None
                    and reloaded_progress.current_step_sequence == 0
                )
                or (
                    reloaded_latest_event is not None
                    and reloaded_latest_event.execution_id == request.event.execution_id
                    and reloaded_progress.current_checkpoint_id == reloaded_latest_event.checkpoint_id
                    and reloaded_progress.last_committed_checkpoint_id == reloaded_latest_event.checkpoint_id
                    and reloaded_progress.current_step_sequence == reloaded_latest_event.step_sequence
                    and reloaded_progress.next_node_id == reloaded_latest_event.next_node_id
                )
            )
        )
        latest_unchanged = (
            (reloaded_latest_event.checkpoint_id if reloaded_latest_event else None)
            == request.event.previous_event_id
        )
        position_unchanged = (
            (
                reloaded_position_event.checkpoint_id
                if reloaded_position_event is not None
                else None
            )
            == request.event.previous_status_event_id
            and (
                reloaded_position_event is None
                or _is_same_workflow_position(reloaded_position_event, request.event)
            )
        )
        state_changed = not (
            progress_unchanged and latest_unchanged and position_unchanged
        )
        conflict_reason = (
            "Checkpoint state changed during append. Revalidate the request before retrying."
            if state_changed
            else "Checkpoint append conflicted with the repository. Revalidate the request before retrying."
        )
        conflict_message = (
            f"{repository_result.message} {conflict_reason}"
            if repository_result.message
            else conflict_reason
        )
        raise checkpoint_history_error(
            "CHECKPOINT_CONFLICT",
            conflict_message,
            "expected_version",
        )

    if repository_result.status == CheckpointRepositoryStatus.NOT_FOUND:
        raise checkpoint_history_error(
            "CHECKPOINT_NOT_FOUND",
            "Execution or previous checkpoint was not found.",
            "execution_id",
        )

    raise checkpoint_history_error(
        "CHECKPOINT_APPEND_FAILED",
        "Checkpoint append could not be completed.",
        "checkpoint",
    )
