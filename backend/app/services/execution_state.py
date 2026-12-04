from app.errors.execution_errors import (
    invalid_transition_error,
    terminal_transition_error,
)
from app.schemas.execution import ExecutionStatus, ExecutionTransitionResult


TERMINAL_EXECUTION_STATUSES = frozenset({
    ExecutionStatus.COMPLETED,
    ExecutionStatus.FAILED,
    ExecutionStatus.CANCELLED,
})


LEGAL_EXECUTION_TRANSITIONS = {
    ExecutionStatus.CREATED: frozenset({
        ExecutionStatus.RUNNING,
        ExecutionStatus.PAUSED,
        ExecutionStatus.FAILED,
        ExecutionStatus.CANCELLED,
    }),
    ExecutionStatus.RUNNING: frozenset({
        ExecutionStatus.AWAITING_CONFIRMATION,
        ExecutionStatus.PAUSED,
        ExecutionStatus.RECOVERY_REQUIRED,
        ExecutionStatus.COMPLETED,
        ExecutionStatus.FAILED,
        ExecutionStatus.CANCELLED,
    }),
    ExecutionStatus.AWAITING_CONFIRMATION: frozenset({
        ExecutionStatus.RUNNING,
        ExecutionStatus.PAUSED,
        ExecutionStatus.RECOVERY_REQUIRED,
        ExecutionStatus.FAILED,
        ExecutionStatus.CANCELLED,
    }),
    ExecutionStatus.PAUSED: frozenset({
        ExecutionStatus.RUNNING,
        ExecutionStatus.RECOVERY_REQUIRED,
        ExecutionStatus.FAILED,
        ExecutionStatus.CANCELLED,
    }),
    ExecutionStatus.RECOVERY_REQUIRED: frozenset({
        ExecutionStatus.RUNNING,
        ExecutionStatus.PAUSED,
        ExecutionStatus.FAILED,
        ExecutionStatus.CANCELLED,
    }),
}


def transition_execution(
    current_status: ExecutionStatus,
    target_status: ExecutionStatus,
) -> ExecutionTransitionResult:
    if current_status == target_status:
        return ExecutionTransitionResult(status=current_status, changed=False)

    if current_status in TERMINAL_EXECUTION_STATUSES:
        raise terminal_transition_error(current_status, target_status)

    allowed_targets = LEGAL_EXECUTION_TRANSITIONS.get(current_status, frozenset())
    if target_status not in allowed_targets:
        raise invalid_transition_error(current_status, target_status)

    return ExecutionTransitionResult(status=target_status, changed=True)
