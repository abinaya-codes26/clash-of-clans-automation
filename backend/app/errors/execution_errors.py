from app.schemas.execution import ExecutionTransitionErrorDetail, ExecutionStatus


class ExecutionTransitionError(Exception):
    def __init__(self, detail: ExecutionTransitionErrorDetail):
        self.detail = detail
        super().__init__(detail.message)


def invalid_transition_error(
    current_status: ExecutionStatus,
    target_status: ExecutionStatus,
) -> ExecutionTransitionError:
    return ExecutionTransitionError(ExecutionTransitionErrorDetail(
        code="INVALID_EXECUTION_TRANSITION",
        message=(
            f"Execution cannot transition from {current_status.value} "
            f"to {target_status.value}."
        ),
        field="status",
    ))


def terminal_transition_error(
    current_status: ExecutionStatus,
    target_status: ExecutionStatus,
) -> ExecutionTransitionError:
    return ExecutionTransitionError(ExecutionTransitionErrorDetail(
        code="TERMINAL_EXECUTION_STATE",
        message=(
            f"Execution in terminal state {current_status.value} cannot "
            f"transition to {target_status.value}."
        ),
        field="status",
    ))
