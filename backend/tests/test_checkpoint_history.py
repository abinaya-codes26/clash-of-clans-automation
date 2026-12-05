from datetime import datetime, timezone

import pytest

from app.errors.checkpoint_errors import CheckpointTransitionError
from app.repositories.checkpoint_repository import (
    CheckpointRepositoryStatus,
    CheckpointRepositoryResult,
)
from app.schemas.checkpoint import (
    CheckpointAppendRequest,
    CheckpointEvent,
    CheckpointEventDraft,
    CheckpointStatus,
    ExecutionProgressPointer,
    RecoveryPosition,
)
from app.schemas.execution import ExecutionStatus
from app.schemas.workflow import WorkflowConnection, WorkflowGraph, WorkflowNode
from app.services.checkpoint_history import (
    _is_same_workflow_position,
    append_checkpoint_event,
    validate_checkpoint_history,
    validate_progress_pointer,
)


class InMemoryCheckpointRepository:
    def __init__(self):
        self.events: dict[str, list[CheckpointEvent]] = {}
        self.pointers: dict[str, ExecutionProgressPointer] = {}
        self.force_conflict = False
        self.conflict_hook = None
        self.append_calls = 0
        self.read_counts = {
            "progress": 0,
            "latest": 0,
            "position": 0,
            "history": 0,
        }

    def get_execution_progress(self, execution_id):
        self.read_counts["progress"] += 1
        return self.pointers.get(execution_id)

    def get_latest_checkpoint_event(self, execution_id):
        self.read_counts["latest"] += 1
        events = self.events.get(execution_id, [])
        return events[-1] if events else None

    def get_latest_event_for_workflow_position(
        self,
        execution_id,
        step_sequence,
        node_id,
        loop_node_id,
        loop_iteration,
        branch_source_port,
        branch_target_port,
        branch_context,
    ):
        self.read_counts["position"] += 1
        matches = [
            event for event in self.events.get(execution_id, [])
            if event.execution_id == execution_id
            and event.step_sequence == step_sequence
            and event.node_id == node_id
            and event.loop_node_id == loop_node_id
            and event.loop_iteration == loop_iteration
            and event.branch_source_port == branch_source_port
            and event.branch_target_port == branch_target_port
            and event.branch_context == branch_context
        ]
        return matches[-1] if matches else None

    def get_latest_loop_event(self, execution_id, loop_node_id):
        matches = [
            event for event in self.events.get(execution_id, [])
            if event.execution_id == execution_id
            and event.node_id == loop_node_id
            and event.loop_node_id == loop_node_id
        ]
        return matches[-1] if matches else None

    def get_checkpoint_history(self, execution_id):
        self.read_counts["history"] += 1
        return list(self.events.get(execution_id, []))

    def append_checkpoint_event_atomic(self, request):
        self.append_calls += 1
        if self.force_conflict:
            self.force_conflict = False
            if self.conflict_hook is not None:
                self.conflict_hook(self)
            return CheckpointRepositoryResult(
                status=CheckpointRepositoryStatus.CONFLICT,
                message="Concurrent checkpoint update.",
            )

        execution_id = request.event.execution_id
        events = self.events.setdefault(execution_id, [])
        event_sequence = max((event.event_sequence for event in events), default=0) + 1

        event = CheckpointEvent(
            **request.event.model_dump(),
            event_sequence=event_sequence,
            committed_at=datetime.now(timezone.utc),
        )
        events.append(event)

        pointer = ExecutionProgressPointer(
            execution_id=execution_id,
            current_checkpoint_id=event.checkpoint_id,
            current_step_sequence=event.step_sequence,
            next_node_id=event.next_node_id,
            last_committed_checkpoint_id=event.checkpoint_id,
            execution_status=request.target_execution_status,
            expected_version=request.expected_version + 1,
        )
        self.pointers[execution_id] = pointer
        return CheckpointRepositoryResult(
            status=CheckpointRepositoryStatus.SUCCESS,
            event=event,
            progress=pointer,
        )


def create_workflow(loop_iterations=3):
    return WorkflowGraph(
        nodes=[
            WorkflowNode(id="start-1", type="manual_start"),
            WorkflowNode(id="loop-1", type="loop", config={
                "maximum_iterations": loop_iterations,
                "exit_condition": "done",
            }),
            WorkflowNode(id="action-1", type="delay", config={"duration_seconds": 1}),
            WorkflowNode(id="stop-1", type="stop"),
        ],
        connections=[
            WorkflowConnection(id="link-start-loop", source="start-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-loop-action", source="loop-1", target="action-1", source_port="loop", target_port="in"),
            WorkflowConnection(id="link-action-loop", source="action-1", target="loop-1", source_port="out", target_port="in"),
            WorkflowConnection(id="link-loop-stop", source="loop-1", target="stop-1", source_port="exit", target_port="in"),
        ],
    )


def create_repository():
    repository = InMemoryCheckpointRepository()
    repository.pointers["execution-1"] = ExecutionProgressPointer(
        execution_id="execution-1",
        current_checkpoint_id=None,
        current_step_sequence=0,
        next_node_id="start-1",
        last_committed_checkpoint_id=None,
        execution_status=ExecutionStatus.CREATED,
        expected_version=0,
    )
    return repository


def draft(
    step_sequence,
    node_id,
    status,
    *,
    checkpoint_id,
    previous_event_id=None,
    previous_status_event_id=None,
    loop_node_id=None,
    loop_iteration=None,
    branch_source_port=None,
    branch_target_port=None,
    branch_context=None,
    next_node_id=None,
    recovery_reason=None,
    recovery_position=None,
    recovery_target_node_id=None,
    recovery_loop_iteration=None,
    recovery_branch_context=None,
    recovery_from_checkpoint_id=None,
    recovery_decision_required=False,
):
    return CheckpointEventDraft(
        execution_id="execution-1",
        checkpoint_id=checkpoint_id,
        step_sequence=step_sequence,
        previous_event_id=previous_event_id,
        previous_status_event_id=previous_status_event_id,
        node_id=node_id,
        loop_node_id=loop_node_id,
        loop_iteration=loop_iteration,
        branch_source_port=branch_source_port,
        branch_target_port=branch_target_port,
        branch_context=branch_context,
        status=status,
        next_node_id=next_node_id,
        recovery_reason=recovery_reason,
        recovery_position=recovery_position,
        recovery_target_node_id=recovery_target_node_id,
        recovery_loop_iteration=recovery_loop_iteration,
        recovery_branch_context=recovery_branch_context,
        recovery_from_checkpoint_id=recovery_from_checkpoint_id,
        recovery_decision_required=recovery_decision_required,
    )


def test_append_first_checkpoint_event_and_progress_pointer():
    repository = create_repository()
    workflow = create_workflow()

    result = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(1, "start-1", CheckpointStatus.PENDING, checkpoint_id="cp-1", next_node_id="loop-1"),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )

    assert result.success is True
    assert result.event.event_sequence == 1
    assert result.progress.current_checkpoint_id == "cp-1"
    assert result.progress.last_committed_checkpoint_id == "cp-1"
    assert result.progress.current_step_sequence == 1


def test_status_events_share_step_sequence_and_append_history():
    repository = create_repository()
    workflow = create_workflow()

    first = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(1, "start-1", CheckpointStatus.PENDING, checkpoint_id="cp-1"),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )
    second = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                1,
                "start-1",
                CheckpointStatus.IN_PROGRESS,
                checkpoint_id="cp-2",
                previous_event_id="cp-1",
                previous_status_event_id="cp-1",
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=1,
        ),
        workflow,
    )

    assert first.success is True
    assert second.success is True
    assert second.event.event_sequence == 2
    assert len(repository.get_checkpoint_history("execution-1")) == 2
    assert second.progress.current_step_sequence == 1


def test_new_workflow_position_increases_step_sequence():
    repository = create_repository()
    workflow = create_workflow()

    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(1, "start-1", CheckpointStatus.COMPLETED, checkpoint_id="cp-1", next_node_id="loop-1"),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )

    result = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                2,
                "loop-1",
                CheckpointStatus.PENDING,
                checkpoint_id="cp-2",
                previous_event_id="cp-1",
                loop_node_id="loop-1",
                loop_iteration=1,
                next_node_id="action-1",
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=1,
        ),
        workflow,
    )

    assert result.success is True
    assert result.event.step_sequence == 2


def test_step_sequence_cannot_decrease():
    repository = create_repository()
    workflow = create_workflow()

    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(1, "start-1", CheckpointStatus.COMPLETED, checkpoint_id="cp-1", next_node_id="loop-1"),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )

    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(2, "loop-1", CheckpointStatus.COMPLETED, checkpoint_id="cp-2", previous_event_id="cp-1", loop_node_id="loop-1", loop_iteration=1, next_node_id="action-1"),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=1,
        ),
        workflow,
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "loop-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-3",
                    previous_event_id="cp-2",
                    loop_node_id="loop-1",
                    loop_iteration=1,
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=2,
            ),
            workflow,
        )

    assert captured.value.detail.code == "INVALID_STEP_SEQUENCE"


def test_previous_event_must_be_latest_global_event():
    repository = create_repository()
    workflow = create_workflow()

    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(1, "start-1", CheckpointStatus.PENDING, checkpoint_id="cp-1"),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "start-1",
                    CheckpointStatus.IN_PROGRESS,
                    checkpoint_id="cp-2",
                    previous_event_id="wrong-event",
                    previous_status_event_id="cp-1",
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=1,
            ),
            workflow,
        )

    assert captured.value.detail.code == "INVALID_PREVIOUS_EVENT"


def test_loop_initial_iteration_and_reentry():
    repository = create_repository()
    workflow = create_workflow(loop_iterations=3)

    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                1,
                "loop-1",
                CheckpointStatus.PENDING,
                checkpoint_id="loop-cp-1",
                loop_node_id="loop-1",
                loop_iteration=1,
                branch_source_port="loop",
                next_node_id="action-1",
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )

    reentry = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                2,
                "loop-1",
                CheckpointStatus.PENDING,
                checkpoint_id="loop-cp-2",
                previous_event_id="loop-cp-1",
                loop_node_id="loop-1",
                loop_iteration=2,
                branch_source_port="loop",
                next_node_id="action-1",
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=1,
        ),
        workflow,
    )

    assert reentry.success is True
    assert reentry.event.loop_iteration == 2


def test_loop_reentry_uses_latest_loop_position_after_body_progress():
    repository = create_repository()
    workflow = create_workflow()

    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                1,
                "loop-1",
                CheckpointStatus.COMPLETED,
                checkpoint_id="loop-cp-1",
                loop_node_id="loop-1",
                loop_iteration=1,
                branch_source_port="loop",
                next_node_id="action-1",
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )
    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                2,
                "action-1",
                CheckpointStatus.COMPLETED,
                checkpoint_id="body-cp-1",
                previous_event_id="loop-cp-1",
                loop_node_id="loop-1",
                loop_iteration=1,
                branch_source_port="out",
                next_node_id="loop-1",
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=1,
        ),
        workflow,
    )

    reentry = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                3,
                "loop-1",
                CheckpointStatus.PENDING,
                checkpoint_id="loop-cp-2",
                previous_event_id="body-cp-1",
                loop_node_id="loop-1",
                loop_iteration=2,
                branch_source_port="loop",
                next_node_id="action-1",
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=2,
        ),
        workflow,
    )

    assert reentry.success is True
    assert reentry.event.loop_iteration == 2


def test_loop_reentry_cannot_repeat_latest_iteration():
    repository = create_repository()
    workflow = create_workflow()
    first = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                1,
                "loop-1",
                CheckpointStatus.PENDING,
                checkpoint_id="loop-cp-1",
                loop_node_id="loop-1",
                loop_iteration=1,
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )
    second = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                2,
                "loop-1",
                CheckpointStatus.PENDING,
                checkpoint_id="loop-cp-2",
                previous_event_id=first.event.checkpoint_id,
                loop_node_id="loop-1",
                loop_iteration=2,
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=1,
        ),
        workflow,
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    3,
                    "loop-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="loop-cp-3",
                    previous_event_id=second.event.checkpoint_id,
                    loop_node_id="loop-1",
                    loop_iteration=2,
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=2,
            ),
            workflow,
        )

    assert captured.value.detail.code == "INVALID_LOOP_REENTRY"


def test_loop_reentry_over_maximum_is_rejected():
    repository = create_repository()
    workflow = create_workflow(loop_iterations=2)

    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                1,
                "loop-1",
                CheckpointStatus.PENDING,
                checkpoint_id="loop-cp-1",
                loop_node_id="loop-1",
                loop_iteration=1,
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    2,
                    "loop-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="loop-cp-2",
                    previous_event_id="loop-cp-1",
                    loop_node_id="loop-1",
                    loop_iteration=3,
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=1,
            ),
            workflow,
        )

    assert captured.value.detail.code in {
        "LOOP_ITERATION_LIMIT_EXCEEDED",
        "INVALID_LOOP_REENTRY",
    }


def test_exit_loop_preserves_iteration_context():
    repository = create_repository()
    workflow = create_workflow(loop_iterations=3)

    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                1,
                "loop-1",
                CheckpointStatus.PENDING,
                checkpoint_id="loop-cp-1",
                loop_node_id="loop-1",
                loop_iteration=1,
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )
    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                2,
                "loop-1",
                CheckpointStatus.PENDING,
                checkpoint_id="loop-cp-2",
                previous_event_id="loop-cp-1",
                loop_node_id="loop-1",
                loop_iteration=2,
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=1,
        ),
        workflow,
    )

    result = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                3,
                "loop-1",
                CheckpointStatus.PENDING,
                checkpoint_id="loop-cp-3",
                previous_event_id="loop-cp-2",
                loop_node_id="loop-1",
                loop_iteration=3,
                branch_source_port="exit",
                next_node_id="stop-1",
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=2,
        ),
        workflow,
    )

    assert result.success is True
    assert result.event.loop_iteration == 3


def test_progress_pointer_mismatch_is_reported():
    repository = create_repository()
    workflow = create_workflow()

    result = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(1, "start-1", CheckpointStatus.PENDING, checkpoint_id="cp-1"),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )
    repository.pointers["execution-1"] = ExecutionProgressPointer(
        execution_id="execution-1",
        current_checkpoint_id="wrong-pointer",
        current_step_sequence=1,
        next_node_id=None,
        last_committed_checkpoint_id="cp-1",
        execution_status=ExecutionStatus.RUNNING,
        expected_version=1,
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "start-1",
                    CheckpointStatus.IN_PROGRESS,
                    checkpoint_id="cp-2",
                    previous_event_id="cp-1",
                    previous_status_event_id="cp-1",
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=1,
            ),
            workflow,
        )

    assert captured.value.detail.code == "PROGRESS_POINTER_MISMATCH"


def test_recovery_event_requires_explicit_target():
    repository = create_repository()
    workflow = create_workflow()

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "start-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-1",
                    recovery_reason="SERVER_RESTART",
                    recovery_position=RecoveryPosition.RESTART_NODE,
                ),
                target_execution_status=ExecutionStatus.RECOVERY_REQUIRED,
                expected_version=0,
            ),
            workflow,
        )

    assert captured.value.detail.code == "RECOVERY_TARGET_REQUIRED"


def test_duplicate_checkpoint_ids_in_history():
    from datetime import datetime, timezone

    first = CheckpointEvent(
        execution_id="execution-1",
        checkpoint_id="duplicate",
        event_sequence=1,
        step_sequence=1,
        node_id="start-1",
        status=CheckpointStatus.PENDING,
        committed_at=datetime.now(timezone.utc),
    )
    second = CheckpointEvent(
        execution_id="execution-1",
        checkpoint_id="duplicate",
        event_sequence=2,
        step_sequence=1,
        previous_event_id="duplicate",
        node_id="start-1",
        status=CheckpointStatus.IN_PROGRESS,
        committed_at=datetime.now(timezone.utc),
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        validate_checkpoint_history([first, second], "execution-1")

    assert captured.value.detail.code == "DUPLICATE_CHECKPOINT_ID"


def test_append_rejects_checkpoint_id_already_in_history():
    repository = create_repository()
    workflow = create_workflow()
    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(1, "start-1", CheckpointStatus.PENDING, checkpoint_id="cp-duplicate"),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    2,
                    "loop-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-duplicate",
                    previous_event_id="cp-duplicate",
                    loop_node_id="loop-1",
                    loop_iteration=1,
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=1,
            ),
            workflow,
        )

    assert captured.value.detail.code == "DUPLICATE_CHECKPOINT_ID"


def test_mixed_execution_history_is_rejected():
    first = CheckpointEvent(
        execution_id="execution-1",
        checkpoint_id="cp-1",
        event_sequence=1,
        step_sequence=1,
        node_id="start-1",
        status=CheckpointStatus.PENDING,
        committed_at=datetime.now(timezone.utc),
    )
    mixed = CheckpointEvent(
        execution_id="execution-2",
        checkpoint_id="cp-2",
        event_sequence=2,
        step_sequence=1,
        previous_event_id="cp-1",
        node_id="start-1",
        status=CheckpointStatus.IN_PROGRESS,
        committed_at=datetime.now(timezone.utc),
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        validate_checkpoint_history([first, mixed], "execution-1")

    assert captured.value.detail.code == "MIXED_EXECUTION_HISTORY"


def test_pointer_execution_mismatch():
    latest = CheckpointEvent(
        execution_id="execution-1",
        checkpoint_id="cp-1",
        event_sequence=1,
        step_sequence=1,
        node_id="start-1",
        status=CheckpointStatus.PENDING,
        committed_at=datetime.now(timezone.utc),
    )
    pointer = ExecutionProgressPointer(
        execution_id="execution-2",
        current_checkpoint_id="cp-1",
        current_step_sequence=1,
        last_committed_checkpoint_id="cp-1",
        execution_status=ExecutionStatus.RUNNING,
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        validate_progress_pointer(pointer, latest, "execution-1")

    assert captured.value.detail.code == "POINTER_EXECUTION_MISMATCH"


def test_workflow_position_includes_branch_ports():
    left = CheckpointEvent(
        execution_id="execution-1",
        checkpoint_id="cp-1",
        event_sequence=1,
        step_sequence=1,
        node_id="start-1",
        branch_source_port="out",
        branch_target_port="in",
        branch_context="normal",
        status=CheckpointStatus.COMPLETED,
        committed_at=datetime.now(timezone.utc),
    )
    for changed_fields in (
        {"branch_source_port": "yes"},
        {"branch_target_port": "other"},
        {"branch_context": "recovery"},
    ):
        position_fields = {
            "branch_source_port": "out",
            "branch_target_port": "in",
            "branch_context": "normal",
        }
        position_fields.update(changed_fields)
        event = CheckpointEventDraft(
            execution_id="execution-1",
            checkpoint_id="cp-2",
            step_sequence=1,
            node_id="start-1",
            status=CheckpointStatus.IN_PROGRESS,
            **position_fields,
        )

        assert _is_same_workflow_position(left, event) is False


@pytest.mark.parametrize(
    ("position_field", "different_value"),
    [
        ("branch_target_port", "other"),
        ("branch_context", "recovery"),
    ],
)
def test_branch_position_identity_fields_produce_different_positions(
    position_field,
    different_value,
):
    left = CheckpointEvent(
        execution_id="execution-1",
        checkpoint_id="cp-1",
        event_sequence=1,
        step_sequence=1,
        node_id="start-1",
        branch_source_port="out",
        branch_target_port="in",
        branch_context="normal",
        status=CheckpointStatus.COMPLETED,
        committed_at=datetime.now(timezone.utc),
    )
    position_fields = {
        "branch_source_port": "out",
        "branch_target_port": "in",
        "branch_context": "normal",
    }
    position_fields[position_field] = different_value
    event = CheckpointEventDraft(
        execution_id="execution-1",
        checkpoint_id="cp-2",
        step_sequence=1,
        node_id="start-1",
        status=CheckpointStatus.IN_PROGRESS,
        **position_fields,
    )

    assert _is_same_workflow_position(left, event) is False


def test_history_status_reference_must_be_for_same_workflow_position():
    first = CheckpointEvent(
        execution_id="execution-1",
        checkpoint_id="cp-1",
        event_sequence=1,
        step_sequence=1,
        node_id="start-1",
        status=CheckpointStatus.PENDING,
        committed_at=datetime.now(timezone.utc),
    )
    second = CheckpointEvent(
        execution_id="execution-1",
        checkpoint_id="cp-2",
        event_sequence=2,
        step_sequence=2,
        previous_event_id="cp-1",
        previous_status_event_id="cp-1",
        node_id="loop-1",
        loop_node_id="loop-1",
        loop_iteration=1,
        status=CheckpointStatus.PENDING,
        committed_at=datetime.now(timezone.utc),
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        validate_checkpoint_history([first, second], "execution-1")

    assert captured.value.detail.code == "INVALID_PREVIOUS_STATUS_EVENT"


def test_recovery_source_must_exist_in_history():
    repository = create_repository()
    workflow = create_workflow()

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "start-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-1",
                    recovery_reason="SERVER_RESTART",
                    recovery_position=RecoveryPosition.RESTART_NODE,
                    recovery_target_node_id="start-1",
                    recovery_from_checkpoint_id="missing-cp",
                    next_node_id="start-1",
                ),
                target_execution_status=ExecutionStatus.RECOVERY_REQUIRED,
                expected_version=0,
            ),
            workflow,
        )

    assert captured.value.detail.code == "INVALID_RECOVERY_SOURCE"


def test_recovery_can_return_to_earlier_node_at_new_step_sequence():
    repository = create_repository()
    workflow = create_workflow()

    start = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                1,
                "start-1",
                CheckpointStatus.COMPLETED,
                checkpoint_id="cp-start",
                next_node_id="loop-1",
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )
    loop = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                2,
                "loop-1",
                CheckpointStatus.COMPLETED,
                checkpoint_id="cp-loop",
                previous_event_id=start.event.checkpoint_id,
                loop_node_id="loop-1",
                loop_iteration=1,
                branch_source_port="loop",
                next_node_id="action-1",
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=1,
        ),
        workflow,
    )

    recovered = append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                3,
                "action-1",
                CheckpointStatus.PENDING,
                checkpoint_id="cp-recovery",
                previous_event_id=loop.event.checkpoint_id,
                loop_node_id="loop-1",
                loop_iteration=1,
                next_node_id="start-1",
                recovery_reason="SERVER_RESTART",
                recovery_position=RecoveryPosition.RESTART_NODE,
                recovery_target_node_id="start-1",
                recovery_from_checkpoint_id="cp-start",
            ),
            target_execution_status=ExecutionStatus.RECOVERY_REQUIRED,
            expected_version=2,
        ),
        workflow,
    )

    assert recovered.success is True
    assert recovered.event.step_sequence == 3
    assert recovered.event.recovery_position == RecoveryPosition.RESTART_NODE


def test_recovery_target_must_exist_in_workflow():
    repository = create_repository()

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "start-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-invalid-target",
                    next_node_id="missing-node",
                    recovery_reason="SERVER_RESTART",
                    recovery_position=RecoveryPosition.RESTART_NODE,
                    recovery_target_node_id="missing-node",
                ),
                target_execution_status=ExecutionStatus.RECOVERY_REQUIRED,
                expected_version=0,
            ),
            create_workflow(),
        )

    assert captured.value.detail.code == "INVALID_RECOVERY_TARGET"


def test_recovery_branch_context_must_resolve_to_selected_branch():
    repository = create_repository()
    workflow = create_workflow()

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "start-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-invalid-branch",
                    branch_source_port="out",
                    next_node_id="loop-1",
                    recovery_reason="OPERATOR_DECISION",
                    recovery_position=RecoveryPosition.SELECT_BRANCH,
                    recovery_target_node_id="loop-1",
                    recovery_branch_context="not-a-port",
                ),
                target_execution_status=ExecutionStatus.RECOVERY_REQUIRED,
                expected_version=0,
            ),
            workflow,
        )

    assert captured.value.detail.code == "INVALID_RECOVERY_BRANCH_CONTEXT"


def test_loop_body_position_requires_loop_context():
    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            create_repository(),
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "action-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-untracked-body",
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=0,
            ),
            create_workflow(),
        )

    assert captured.value.detail.code == "INVALID_LOOP_BODY_POSITION"


def test_loop_exit_cannot_resolve_into_loop_body():
    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            create_repository(),
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "loop-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-invalid-exit",
                    loop_node_id="loop-1",
                    loop_iteration=1,
                    branch_source_port="exit",
                    next_node_id="action-1",
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=0,
            ),
            create_workflow(),
        )

    assert captured.value.detail.code in {
        "INVALID_NEXT_NODE_CONNECTION",
        "INVALID_LOOP_BRANCH",
    }


def test_loop_branch_must_resolve_to_valid_loop_body_successor():
    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            create_repository(),
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "loop-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-invalid-loop",
                    loop_node_id="loop-1",
                    loop_iteration=1,
                    branch_source_port="loop",
                    next_node_id="stop-1",
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=0,
            ),
            create_workflow(),
        )

    assert captured.value.detail.code in {
        "INVALID_NEXT_NODE_CONNECTION",
        "INVALID_LOOP_BRANCH",
    }


@pytest.mark.parametrize("target_node_id", ["stop-1", "outside-1"])
def test_malformed_loop_connection_targeting_non_body_node_is_rejected(target_node_id):
    workflow = create_workflow()
    if target_node_id == "outside-1":
        workflow.nodes.append(WorkflowNode(id="outside-1", type="delay", config={"duration_seconds": 1}))
        workflow.connections.append(
            WorkflowConnection(
                id="link-loop-outside",
                source="loop-1",
                target="outside-1",
                source_port="loop",
                target_port="in",
            )
        )
    else:
        workflow.connections = [
            connection for connection in workflow.connections
            if not (
                connection.source == "loop-1"
                and connection.source_port == "loop"
            )
        ]
        workflow.connections.append(
            WorkflowConnection(
                id="link-loop-stop",
                source="loop-1",
                target="stop-1",
                source_port="loop",
                target_port="in",
            )
        )

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            create_repository(),
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "loop-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-invalid-loop-body",
                    loop_node_id="loop-1",
                    loop_iteration=1,
                    branch_source_port="loop",
                    branch_target_port="in",
                    next_node_id=target_node_id,
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=0,
            ),
            workflow,
        )

    assert captured.value.detail.code == "INVALID_LOOP_BRANCH"


def test_recovery_loop_iteration_respects_maximum_iterations():
    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            create_repository(),
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "action-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-invalid-recovery-iteration",
                    loop_node_id="loop-1",
                    loop_iteration=3,
                    next_node_id="loop-1",
                    recovery_reason="OPERATOR_DECISION",
                    recovery_position=RecoveryPosition.RETURN_TO_LOOP_NODE,
                    recovery_target_node_id="loop-1",
                    recovery_loop_iteration=3,
                ),
                target_execution_status=ExecutionStatus.RECOVERY_REQUIRED,
                expected_version=0,
            ),
            create_workflow(loop_iterations=2),
        )

    assert captured.value.detail.code == "RECOVERY_LOOP_ITERATION_LIMIT_EXCEEDED"


def test_recovery_event_must_not_reuse_position_key():
    repository = create_repository()
    workflow = create_workflow()

    append_checkpoint_event(
        repository,
        CheckpointAppendRequest(
            event=draft(
                1,
                "start-1",
                CheckpointStatus.PENDING,
                checkpoint_id="cp-1",
                next_node_id="loop-1",
            ),
            target_execution_status=ExecutionStatus.RUNNING,
            expected_version=0,
        ),
        workflow,
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "start-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="cp-2",
                    previous_event_id="cp-1",
                    recovery_reason="SERVER_RESTART",
                    recovery_position=RecoveryPosition.RESUME_CURRENT,
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=1,
            ),
            workflow,
        )

    assert captured.value.detail.code == "RECOVERY_POSITION_REUSED"


def test_repository_conflict_reloads_without_blind_retry():
    repository = create_repository()
    repository.force_conflict = True
    workflow = create_workflow()

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(1, "start-1", CheckpointStatus.PENDING, checkpoint_id="cp-1"),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=0,
            ),
            workflow,
        )

    assert captured.value.detail.code == "CHECKPOINT_CONFLICT"
    assert "Revalidate" in captured.value.detail.message
    assert repository.get_checkpoint_history("execution-1") == []
    assert repository.append_calls == 1
    assert repository.read_counts == {
        "progress": 2,
        "latest": 2,
        "position": 2,
        "history": 3,
    }


def test_repository_conflict_compares_reloaded_state_with_append_request():
    repository = create_repository()
    repository.force_conflict = True

    def commit_concurrent_event(target):
        event = CheckpointEvent(
            execution_id="execution-1",
            checkpoint_id="concurrent-cp",
            event_sequence=1,
            step_sequence=1,
            node_id="start-1",
            status=CheckpointStatus.PENDING,
            committed_at=datetime.now(timezone.utc),
        )
        target.events["execution-1"] = [event]
        target.pointers["execution-1"] = ExecutionProgressPointer(
            execution_id="execution-1",
            current_checkpoint_id=event.checkpoint_id,
            current_step_sequence=event.step_sequence,
            last_committed_checkpoint_id=event.checkpoint_id,
            execution_status=ExecutionStatus.RUNNING,
            expected_version=1,
        )

    repository.conflict_hook = commit_concurrent_event

    with pytest.raises(CheckpointTransitionError) as captured:
        append_checkpoint_event(
            repository,
            CheckpointAppendRequest(
                event=draft(
                    1,
                    "start-1",
                    CheckpointStatus.PENDING,
                    checkpoint_id="request-cp",
                ),
                target_execution_status=ExecutionStatus.RUNNING,
                expected_version=0,
            ),
            create_workflow(),
        )

    assert captured.value.detail.code == "CHECKPOINT_CONFLICT"
    assert "state changed" in captured.value.detail.message
    assert repository.append_calls == 1


def test_checkpoint_history_validates_event_sequence_and_previous_event():
    valid_event = CheckpointEvent(
        execution_id="execution-1",
        checkpoint_id="cp-1",
        event_sequence=1,
        step_sequence=1,
        previous_event_id=None,
        previous_status_event_id=None,
        node_id="start-1",
        status=CheckpointStatus.PENDING,
        committed_at=datetime.now(timezone.utc),
    )

    validate_checkpoint_history([valid_event])

    invalid_event = CheckpointEvent(
        execution_id="execution-1",
        checkpoint_id="cp-2",
        event_sequence=1,
        step_sequence=1,
        previous_event_id="wrong-event",
        previous_status_event_id=None,
        node_id="start-1",
        status=CheckpointStatus.IN_PROGRESS,
        committed_at=datetime.now(timezone.utc),
    )

    with pytest.raises(CheckpointTransitionError) as captured:
        validate_checkpoint_history([valid_event, invalid_event])

    assert captured.value.detail.code in {
        "INVALID_EVENT_SEQUENCE",
        "INVALID_PREVIOUS_EVENT",
    }
