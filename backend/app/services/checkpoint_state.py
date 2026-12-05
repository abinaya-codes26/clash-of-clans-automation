from app.errors.checkpoint_errors import (
    invalid_checkpoint_transition_error,
    terminal_checkpoint_transition_error,
)
from app.schemas.checkpoint import CheckpointStatus, CheckpointTransitionResult


TERMINAL_CHECKPOINT_STATUSES = frozenset({
    CheckpointStatus.COMPLETED,
    CheckpointStatus.FAILED,
    CheckpointStatus.SKIPPED,
})


LEGAL_CHECKPOINT_TRANSITIONS = {
    CheckpointStatus.PENDING: frozenset({
        CheckpointStatus.IN_PROGRESS,
        CheckpointStatus.SKIPPED,
        CheckpointStatus.FAILED,
    }),
    CheckpointStatus.IN_PROGRESS: frozenset({
        CheckpointStatus.AWAITING_CONFIRMATION,
        CheckpointStatus.COMPLETED,
        CheckpointStatus.FAILED,
        CheckpointStatus.SKIPPED,
    }),
    CheckpointStatus.AWAITING_CONFIRMATION: frozenset({
        CheckpointStatus.COMPLETED,
        CheckpointStatus.FAILED,
        CheckpointStatus.IN_PROGRESS,
    }),
}


def transition_checkpoint(
    current_status: CheckpointStatus,
    target_status: CheckpointStatus,
) -> CheckpointTransitionResult:
    if current_status == target_status:
        return CheckpointTransitionResult(status=current_status, changed=False)

    if current_status in TERMINAL_CHECKPOINT_STATUSES:
        raise terminal_checkpoint_transition_error(current_status, target_status)

    allowed_targets = LEGAL_CHECKPOINT_TRANSITIONS.get(
        current_status,
        frozenset(),
    )
    if target_status not in allowed_targets:
        raise invalid_checkpoint_transition_error(current_status, target_status)

    return CheckpointTransitionResult(status=target_status, changed=True)
