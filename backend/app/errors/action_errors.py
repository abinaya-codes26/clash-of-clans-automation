from pydantic import BaseModel, ConfigDict

from app.schemas.action_tracking import (
    ActionAttemptStatus,
    DispatchClaimStatus,
    LogicalActionStatus,
)


class ActionTransitionErrorDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    field: str = "status"


class ActionTransitionError(Exception):
    def __init__(self, detail: ActionTransitionErrorDetail):
        self.detail = detail
        super().__init__(detail.message)


def invalid_logical_action_transition_error(
    current_status: LogicalActionStatus,
    target_status: LogicalActionStatus,
) -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="INVALID_LOGICAL_ACTION_TRANSITION",
        message=(
            f"Logical action cannot transition from {current_status.value} "
            f"to {target_status.value}."
        ),
    ))


def terminal_logical_action_transition_error(
    current_status: LogicalActionStatus,
    target_status: LogicalActionStatus,
) -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="TERMINAL_LOGICAL_ACTION_STATE",
        message=(
            f"Logical action in terminal state {current_status.value} "
            f"cannot transition to {target_status.value}."
        ),
    ))


def invalid_action_attempt_transition_error(
    current_status: ActionAttemptStatus,
    target_status: ActionAttemptStatus,
) -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="INVALID_ACTION_ATTEMPT_TRANSITION",
        message=(
            f"Action attempt cannot transition from {current_status.value} "
            f"to {target_status.value}."
        ),
    ))


def terminal_action_attempt_transition_error(
    current_status: ActionAttemptStatus,
    target_status: ActionAttemptStatus,
) -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="TERMINAL_ACTION_ATTEMPT_STATE",
        message=(
            f"Action attempt in terminal state {current_status.value} "
            f"cannot transition to {target_status.value}."
        ),
    ))


def invalid_reconciliation_error(
    message: str,
    field: str = "external_outcome",
) -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="INVALID_ACTION_RECONCILIATION",
        message=message,
        field=field,
    ))


def confirmed_outcome_immutable_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="CONFIRMED_OUTCOME_IMMUTABLE",
        message="A confirmed action outcome is immutable and cannot be overwritten.",
        field="external_outcome",
    ))


def unsafe_attempt_supersession_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="UNSAFE_ATTEMPT_SUPERSESSION",
        message=(
            "An attempt cannot be SUPERSEDED while external delivery or effect "
            "may still have occurred."
        ),
        field="status",
    ))


def invalid_dispatch_claim_transition_error(
    current_status: DispatchClaimStatus,
    target_status: DispatchClaimStatus,
) -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="INVALID_DISPATCH_CLAIM_TRANSITION",
        message=(
            f"Dispatch claim cannot transition from {current_status.value} "
            f"to {target_status.value}."
        ),
    ))


def terminal_dispatch_claim_transition_error(
    current_status: DispatchClaimStatus,
    target_status: DispatchClaimStatus,
) -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="TERMINAL_DISPATCH_CLAIM_STATE",
        message=(
            f"Dispatch claim in terminal state {current_status.value} "
            f"cannot transition to {target_status.value}."
        ),
    ))


def unsafe_claim_resolution_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="UNSAFE_CLAIM_RESOLUTION",
        message=(
            "A dispatch claim can be resolved only with confirmed applied, "
            "confirmed not-applied, or guaranteed no-effect evidence."
        ),
        field="resolution_evidence",
    ))


def invalid_idempotency_key_error(field: str = "idempotency_key") -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="INVALID_IDEMPOTENCY_KEY",
        message="An idempotency key must be present and non-empty.",
        field=field,
    ))


def idempotency_conflict_error(
    message: str,
    field: str = "idempotency_key",
) -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="IDEMPOTENCY_KEY_CONFLICT",
        message=message,
        field=field,
    ))


def invalid_duplicate_attempt_error(message: str) -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="DUPLICATE_ATTEMPT_CONFLICT",
        message=message,
        field="attempt_id",
    ))


def retry_not_authorized_error(message: str) -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="RETRY_NOT_AUTHORIZED",
        message=message,
        field="retry_authorization_id",
    ))


def invalid_retry_attempt_error(message: str, field: str = "attempt_sequence") -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="INVALID_RETRY_ATTEMPT",
        message=message,
        field=field,
    ))


def unresolved_dispatch_claim_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="UNRESOLVED_DISPATCH_CLAIM",
        message="A retry is not allowed while an unresolved dispatch claim exists.",
        field="dispatch_claim",
    ))


def dispatch_claim_snapshot_required_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="DISPATCH_CLAIM_SNAPSHOT_REQUIRED",
        message=(
            "A complete execution-level dispatch claim snapshot is required "
            "to prove that no unresolved claim exists."
        ),
        field="execution_claim_snapshot",
    ))


def outcome_persistence_required_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="ACTION_OUTCOME_NOT_PERSISTED",
        message=(
            "A reconciled action outcome must be persisted before completed "
            "checkpoint commitment or execution advancement."
        ),
        field="outcome_persisted",
    ))


def idempotency_lookup_required_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="IDEMPOTENCY_LOOKUP_REQUIRED",
        message=(
            "Before accepting a new attempt, look up (execution_id, idempotency_key). "
            "A missing existing attempt is valid only after that lookup was performed."
        ),
        field="idempotency_lookup",
    ))


def unsafe_execution_state_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="UNSAFE_EXECUTION_STATE",
        message="The execution is not in an approved state for retry.",
        field="execution_status",
    ))


def unsafe_checkpoint_state_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="UNSAFE_CHECKPOINT_STATE",
        message="The checkpoint state is not safe for retry.",
        field="checkpoint_safe_for_retry",
    ))


def invalid_lease_fencing_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="INVALID_LEASE_FENCING",
        message="The lease/fencing context is invalid.",
        field="lease_fencing_valid",
    ))


def maximum_attempts_exceeded_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="MAXIMUM_ATTEMPTS_EXCEEDED",
        message="The configured maximum attempt limit has been reached.",
        field="maximum_attempts",
    ))


def invalid_action_slot_error() -> ActionTransitionError:
    return ActionTransitionError(ActionTransitionErrorDetail(
        code="INVALID_ACTION_SLOT",
        message="The retry does not retain the same logical action and action slot.",
        field="logical_action",
    ))
