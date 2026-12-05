from app.schemas.checkpoint import CheckpointStatus, CheckpointTransitionErrorDetail


class CheckpointTransitionError(Exception):
    def __init__(self, detail: CheckpointTransitionErrorDetail):
        self.detail = detail
        super().__init__(detail.message)


def invalid_checkpoint_transition_error(
    current_status: CheckpointStatus,
    target_status: CheckpointStatus,
) -> CheckpointTransitionError:
    return CheckpointTransitionError(CheckpointTransitionErrorDetail(
        code="INVALID_CHECKPOINT_TRANSITION",
        message=(
            f"Checkpoint cannot transition from {current_status.value} "
            f"to {target_status.value}."
        ),
        field="status",
    ))


def terminal_checkpoint_transition_error(
    current_status: CheckpointStatus,
    target_status: CheckpointStatus,
) -> CheckpointTransitionError:
    return CheckpointTransitionError(CheckpointTransitionErrorDetail(
        code="TERMINAL_CHECKPOINT_STATE",
        message=(
            f"Checkpoint in terminal state {current_status.value} cannot "
            f"transition to {target_status.value}."
        ),
        field="status",
    ))


def checkpoint_history_error(
    code: str,
    message: str,
    field: str,
) -> CheckpointTransitionError:
    return CheckpointTransitionError(CheckpointTransitionErrorDetail(
        code=code,
        message=message,
        field=field,
    ))
