from datetime import datetime, timezone

from app.errors.action_errors import (
    dispatch_claim_snapshot_required_error,
    idempotency_lookup_required_error,
    idempotency_conflict_error,
    invalid_duplicate_attempt_error,
    invalid_idempotency_key_error,
    invalid_retry_attempt_error,
    retry_not_authorized_error,
    unresolved_dispatch_claim_error,
    unsafe_execution_state_error,
    unsafe_checkpoint_state_error,
    invalid_lease_fencing_error,
    maximum_attempts_exceeded_error,
    invalid_action_slot_error,
)
from app.schemas.action_tracking import (
    ActionAttempt,
    ActionAttemptIdempotencyRequest,
    ActionAttemptStatus,
    ActionAttemptIdempotencyResult,
    DispatchClaim,
    DispatchClaimStatus,
    ExternalActionOutcome,
    LogicalActionStatus,
    RetryAuthorization,
    SafeRetryValidationRequest,
    SafeRetryValidationResult,
)
from app.schemas.execution import ExecutionStatus


UNRESOLVED_CLAIM_STATUSES = frozenset({
    DispatchClaimStatus.CLAIMED,
    DispatchClaimStatus.DISPATCHED,
    DispatchClaimStatus.STALE,
    DispatchClaimStatus.ISOLATED,
})


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def validate_idempotency_key(execution_id: str, idempotency_key: str) -> None:
    if not execution_id or not execution_id.strip():
        raise idempotency_conflict_error(
            "The idempotency key is missing its execution scope.",
            "execution_id",
        )
    if not idempotency_key or not idempotency_key.strip():
        raise invalid_idempotency_key_error()


def validate_payload_fingerprint(
    supplied_fingerprint: str,
    existing_fingerprint: str,
) -> None:
    if not supplied_fingerprint or not supplied_fingerprint.strip():
        raise idempotency_conflict_error(
            "A payload fingerprint must be present and non-empty.",
            "payload_fingerprint",
        )
    if supplied_fingerprint != existing_fingerprint:
        raise idempotency_conflict_error(
            "The idempotency key is already associated with a different payload fingerprint.",
            "payload_fingerprint",
        )


def validate_duplicate_attempt(
    requested_attempt: ActionAttempt,
    existing_attempt: ActionAttempt,
) -> bool:
    if existing_attempt.execution_id != requested_attempt.execution_id:
        raise idempotency_conflict_error(
            "The idempotency key is scoped to a different execution.",
            "execution_id",
        )
    if existing_attempt.logical_action_id != requested_attempt.logical_action_id:
        raise idempotency_conflict_error(
            "The idempotency key is already associated with a different logical action.",
            "logical_action_id",
        )
    if existing_attempt.attempt_id != requested_attempt.attempt_id:
        raise idempotency_conflict_error(
            "The idempotency key is already associated with a different attempt.",
            "attempt_id",
        )
    if existing_attempt.idempotency_key != requested_attempt.idempotency_key:
        raise idempotency_conflict_error(
            "The supplied idempotency key does not match the existing attempt.",
            "idempotency_key",
        )
    if existing_attempt.attempt_sequence != requested_attempt.attempt_sequence:
        raise invalid_duplicate_attempt_error(
            "The duplicate attempt has a conflicting attempt sequence.",
        )
    validate_payload_fingerprint(
        requested_attempt.payload_fingerprint,
        existing_attempt.payload_fingerprint,
    )
    return (
        existing_attempt.execution_id == requested_attempt.execution_id
        and existing_attempt.logical_action_id == requested_attempt.logical_action_id
        and existing_attempt.attempt_id == requested_attempt.attempt_id
        and existing_attempt.idempotency_key == requested_attempt.idempotency_key
        and existing_attempt.attempt_sequence == requested_attempt.attempt_sequence
        and existing_attempt.payload_fingerprint == requested_attempt.payload_fingerprint
    )


def validate_attempt_history(
    attempt_history: list[ActionAttempt],
    previous_attempt: ActionAttempt,
    new_attempt: ActionAttempt,
) -> list[ActionAttempt]:
    for attempt in attempt_history:
        if attempt.execution_id != previous_attempt.execution_id:
            raise invalid_retry_attempt_error(
                "Attempt history contains an attempt from a different execution.",
                "attempt_history",
            )

    attempt_ids = [attempt.attempt_id for attempt in attempt_history]
    if len(attempt_ids) != len(set(attempt_ids)):
        raise invalid_retry_attempt_error(
            "Attempt history contains duplicate attempt IDs.",
            "attempt_history",
        )

    idempotency_keys = [attempt.idempotency_key for attempt in attempt_history]
    if len(idempotency_keys) != len(set(idempotency_keys)):
        raise invalid_retry_attempt_error(
            "Attempt history contains duplicate idempotency keys.",
            "attempt_history",
        )

    same_action_history = [
        attempt for attempt in attempt_history
        if (
            attempt.execution_id == previous_attempt.execution_id
            and attempt.logical_action_id == previous_attempt.logical_action_id
        )
    ]

    sequences = [attempt.attempt_sequence for attempt in same_action_history]
    if len(sequences) != len(set(sequences)):
        raise invalid_retry_attempt_error(
            "Attempt history contains duplicate attempt sequences.",
            "attempt_history",
        )

    previous_history_attempt = next(
        (
            attempt for attempt in same_action_history
            if attempt.attempt_id == previous_attempt.attempt_id
        ),
        None,
    )
    if previous_history_attempt is None:
        raise invalid_retry_attempt_error(
            "The supplied attempt history must contain the previous attempt.",
            "attempt_history",
        )
    if (
        previous_history_attempt.attempt_sequence != previous_attempt.attempt_sequence
        or previous_history_attempt.idempotency_key != previous_attempt.idempotency_key
        or previous_history_attempt.payload_fingerprint != previous_attempt.payload_fingerprint
    ):
        raise invalid_retry_attempt_error(
            "The supplied previous attempt conflicts with attempt history.",
            "attempt_history",
        )

    ordered_sequences = sorted(sequences)
    if ordered_sequences != list(range(1, previous_attempt.attempt_sequence + 1)):
        raise invalid_retry_attempt_error(
            "Attempt sequences must be continuous from 1 through the previous attempt.",
            "attempt_history",
        )

    latest_attempt = max(
        same_action_history,
        key=lambda attempt: attempt.attempt_sequence,
    )
    if latest_attempt.attempt_id != previous_attempt.attempt_id:
        raise invalid_retry_attempt_error(
            "The previous attempt is not the latest attempt in supplied history.",
            "attempt_history",
        )

    if new_attempt.attempt_id in attempt_ids:
        raise invalid_retry_attempt_error(
            "The new attempt ID is already present in attempt history.",
            "attempt_id",
        )
    if new_attempt.idempotency_key in idempotency_keys:
        raise invalid_retry_attempt_error(
            "The new idempotency key is already used by attempt history.",
            "idempotency_key",
        )

    return same_action_history


def validate_action_attempt_idempotency(
    requested_attempt: ActionAttempt,
    existing_attempt: ActionAttempt | None = None,
    key_lookup_performed: bool = False,
) -> ActionAttemptIdempotencyResult:
    """Validate execution-scoped key lookup and duplicate/new-attempt semantics.

    Callers/repository integration must look up
    (execution_id, idempotency_key) before invoking this function for a new
    attempt. existing_attempt=None is meaningful only when
    key_lookup_performed=True: it means the lookup was performed and no record
    exists. key_lookup_performed=False rejects new-attempt acceptance.
    """
    validate_idempotency_key(
        requested_attempt.execution_id,
        requested_attempt.idempotency_key,
    )

    if existing_attempt is not None:
        key_lookup_performed = True

    if not key_lookup_performed:
        raise idempotency_lookup_required_error()

    if existing_attempt is not None:
        duplicate = validate_duplicate_attempt(
            requested_attempt,
            existing_attempt,
        )
        if duplicate:
            return ActionAttemptIdempotencyResult(
                duplicate=True,
                dispatch_allowed=False,
                attempt=existing_attempt,
            )

    if requested_attempt.attempt_sequence == 1:
        return ActionAttemptIdempotencyResult(
            duplicate=False,
            dispatch_allowed=True,
            attempt=requested_attempt,
        )

    if requested_attempt.retry_authorization_id is None:
        raise retry_not_authorized_error(
            "Subsequent attempts require an explicit retry authorization.",
        )

    return ActionAttemptIdempotencyResult(
        duplicate=False,
        dispatch_allowed=True,
        attempt=requested_attempt,
    )


validate_attempt_idempotency = validate_action_attempt_idempotency


def validate_safe_retry_authorization(
    request: SafeRetryValidationRequest,
) -> SafeRetryValidationResult:
    """Purely validate supplied retry prerequisites.

    Repository integration is responsible for loading and proving the
    execution status, checkpoint state, lease/fencing context, attempt history,
    complete execution claim snapshot, authorization identity, and idempotency
    lookup result.
    """
    logical_action = request.logical_action
    previous_attempt = request.previous_attempt
    new_attempt = request.new_attempt

    if (
        logical_action.execution_id != previous_attempt.execution_id
        or logical_action.logical_action_id != previous_attempt.logical_action_id
        or logical_action.execution_id != new_attempt.execution_id
        or logical_action.logical_action_id != new_attempt.logical_action_id
    ):
        raise invalid_action_slot_error()

    if logical_action.status != LogicalActionStatus.CONFIRMED_NOT_APPLIED:
        raise retry_not_authorized_error(
            "The logical action must be reconciled as confirmed-not-applied.",
        )

    if request.execution_status not in {
        ExecutionStatus.RUNNING,
    }:
        raise unsafe_execution_state_error()

    if not request.checkpoint_safe_for_retry:
        raise unsafe_checkpoint_state_error()

    if not request.lease_fencing_valid:
        raise invalid_lease_fencing_error()

    same_action_history = validate_attempt_history(
        request.attempt_history,
        previous_attempt,
        new_attempt,
    )

    if (
        len(same_action_history) >= request.maximum_attempts
        or previous_attempt.attempt_sequence >= request.maximum_attempts
    ):
        raise maximum_attempts_exceeded_error()

    validate_retry_attempt(
        previous_attempt,
        request.previous_claim,
        new_attempt,
        request.retry_authorization,
        request.execution_claim_snapshot,
        request.validation_time,
    )

    if not request.key_lookup_performed:
        raise idempotency_lookup_required_error()

    if request.existing_attempt is not None:
        duplicate = validate_duplicate_attempt(
            new_attempt,
            request.existing_attempt,
        )
        if duplicate:
            return SafeRetryValidationResult(
                accepted=False,
                reason="The retry request duplicates an existing attempt; no new dispatch is authorized.",
                retry_attempt=request.existing_attempt,
                duplicate=True,
            )

    return SafeRetryValidationResult(
        accepted=True,
        reason="Retry authorization and supplied safety prerequisites are valid.",
        retry_attempt=new_attempt,
        duplicate=False,
    )


def validate_action_attempt_idempotency_request(
    request: ActionAttemptIdempotencyRequest,
) -> ActionAttemptIdempotencyResult:
    return validate_action_attempt_idempotency(
        request.requested_attempt,
        existing_attempt=request.existing_attempt,
        key_lookup_performed=request.key_lookup_performed,
    )


def validate_retry_attempt(
    previous_attempt: ActionAttempt,
    previous_claim: DispatchClaim | None,
    new_attempt: ActionAttempt,
    retry_authorization: RetryAuthorization | None,
    execution_claim_snapshot: list[DispatchClaim] | None = None,
    validation_time: datetime | None = None,
) -> ActionAttempt:
    """Validate retry identity and locally available prerequisites.

    Attempt-limit enforcement and execution/checkpoint/lease safety require
    repository-provided state; those fields are not present in the existing
    backend contracts. Authorization consumption status is also unavailable
    and must be enforced atomically by the future repository integration.
    """
    if retry_authorization is None:
        raise retry_not_authorized_error(
            "A retry requires explicit retry authorization.",
        )

    if (
        retry_authorization.execution_id != previous_attempt.execution_id
        or retry_authorization.logical_action_id != previous_attempt.logical_action_id
    ):
        raise retry_not_authorized_error(
            "Retry authorization does not match the previous execution or logical action.",
        )
    if retry_authorization.previous_attempt_id != previous_attempt.attempt_id:
        raise retry_not_authorized_error(
            "Retry authorization does not reference the previous attempt.",
        )

    current_time = _as_utc(validation_time or datetime.now(timezone.utc))
    if _as_utc(retry_authorization.authorized_at) > current_time:
        raise retry_not_authorized_error(
            "Retry authorization is not yet valid.",
        )
    if (
        retry_authorization.expires_at is not None
        and _as_utc(retry_authorization.expires_at) <= current_time
    ):
        raise retry_not_authorized_error(
            "Retry authorization has expired.",
        )

    if new_attempt.logical_action_id != previous_attempt.logical_action_id:
        raise invalid_retry_attempt_error(
            "A retry must use the same logical action ID.",
            "logical_action_id",
        )
    if new_attempt.execution_id != previous_attempt.execution_id:
        raise invalid_retry_attempt_error(
            "A retry must use the same execution.",
            "execution_id",
        )
    if new_attempt.attempt_id == previous_attempt.attempt_id:
        raise invalid_retry_attempt_error(
            "A retry must use a new attempt ID.",
            "attempt_id",
        )
    if new_attempt.idempotency_key == previous_attempt.idempotency_key:
        raise invalid_retry_attempt_error(
            "A retry must use a new idempotency key.",
            "idempotency_key",
        )
    if new_attempt.attempt_sequence != previous_attempt.attempt_sequence + 1:
        raise invalid_retry_attempt_error(
            "A retry attempt sequence must increment the previous attempt sequence exactly once.",
            "attempt_sequence",
        )
    if new_attempt.payload_fingerprint != previous_attempt.payload_fingerprint:
        raise invalid_retry_attempt_error(
            "A retry must preserve the logical action payload fingerprint.",
            "payload_fingerprint",
        )
    if new_attempt.retry_authorization_id != retry_authorization.retry_authorization_id:
        raise retry_not_authorized_error(
            "The new attempt must reference the explicit retry authorization.",
        )

    if (
        previous_attempt.status != ActionAttemptStatus.CONFIRMED_NOT_APPLIED
        or previous_attempt.external_outcome != ExternalActionOutcome.CONFIRMED_NOT_APPLIED
    ):
        raise retry_not_authorized_error(
            "A retry is allowed only after confirmed-not-applied reconciliation.",
        )

    if previous_claim is None:
        raise invalid_retry_attempt_error(
            "A retry requires the previous attempt dispatch claim to be resolved.",
            "dispatch_claim",
        )
    if (
        previous_claim.execution_id != previous_attempt.execution_id
        or previous_claim.logical_action_id != previous_attempt.logical_action_id
        or previous_claim.attempt_id != previous_attempt.attempt_id
        or previous_claim.idempotency_key != previous_attempt.idempotency_key
    ):
        raise invalid_retry_attempt_error(
            "The previous dispatch claim does not match the previous attempt.",
            "dispatch_claim",
        )
    if previous_claim.status != DispatchClaimStatus.RESOLVED:
        raise invalid_retry_attempt_error(
            "The previous dispatch claim must be resolved before retry.",
            "dispatch_claim",
        )

    if execution_claim_snapshot is None:
        raise dispatch_claim_snapshot_required_error()

    for claim in execution_claim_snapshot:
        if claim.execution_id != previous_attempt.execution_id:
            raise unresolved_dispatch_claim_error()
        if claim.status in UNRESOLVED_CLAIM_STATUSES:
            raise unresolved_dispatch_claim_error()

    validate_idempotency_key(
        new_attempt.execution_id,
        new_attempt.idempotency_key,
    )
    return new_attempt


validate_action_retry = validate_retry_attempt
