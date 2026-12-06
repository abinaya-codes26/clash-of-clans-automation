from app.errors.action_errors import (
    confirmed_outcome_immutable_error,
    invalid_action_attempt_transition_error,
    invalid_dispatch_claim_transition_error,
    invalid_logical_action_transition_error,
    invalid_reconciliation_error,
    terminal_action_attempt_transition_error,
    terminal_dispatch_claim_transition_error,
    terminal_logical_action_transition_error,
    unsafe_attempt_supersession_error,
    unsafe_claim_resolution_error,
    outcome_persistence_required_error,
)
from app.schemas.action_tracking import (
    ActionOutcomeCheckpointRequest,
    ActionOutcomeCheckpointResult,
    ActionAttemptStatus,
    ActionAttemptTransitionResult,
    DispatchClaimStatus,
    DispatchClaimTransitionResult,
    ExternalActionOutcome,
    ExternalReconciliationEvidence,
    LogicalActionStatus,
    LogicalActionTransitionResult,
)


TERMINAL_LOGICAL_ACTION_STATUSES = frozenset({
    LogicalActionStatus.CONFIRMED_APPLIED,
    LogicalActionStatus.EXHAUSTED,
    LogicalActionStatus.SUPERSEDED,
    LogicalActionStatus.FAILED,
    LogicalActionStatus.CANCELLED,
})


LEGAL_LOGICAL_ACTION_TRANSITIONS = {
    LogicalActionStatus.PENDING: frozenset({
        LogicalActionStatus.READY,
        LogicalActionStatus.DISPATCH_PENDING,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    }),
    LogicalActionStatus.READY: frozenset({
        LogicalActionStatus.DISPATCH_PENDING,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    }),
    LogicalActionStatus.DISPATCH_PENDING: frozenset({
        LogicalActionStatus.IN_PROGRESS,
        LogicalActionStatus.UNKNOWN,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    }),
    LogicalActionStatus.IN_PROGRESS: frozenset({
        LogicalActionStatus.CONFIRMED_APPLIED,
        LogicalActionStatus.CONFIRMED_NOT_APPLIED,
        LogicalActionStatus.UNKNOWN,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    }),
    LogicalActionStatus.CONFIRMED_APPLIED: frozenset(),
    LogicalActionStatus.CONFIRMED_NOT_APPLIED: frozenset({
        LogicalActionStatus.READY,
        LogicalActionStatus.DISPATCH_PENDING,
        LogicalActionStatus.EXHAUSTED,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    }),
    LogicalActionStatus.UNKNOWN: frozenset({
        LogicalActionStatus.CONFIRMED_APPLIED,
        LogicalActionStatus.CONFIRMED_NOT_APPLIED,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    }),
    LogicalActionStatus.EXHAUSTED: frozenset(),
    LogicalActionStatus.SUPERSEDED: frozenset(),
    LogicalActionStatus.FAILED: frozenset(),
    LogicalActionStatus.CANCELLED: frozenset(),
}


TERMINAL_ACTION_ATTEMPT_STATUSES = frozenset({
    ActionAttemptStatus.CONFIRMED_APPLIED,
    ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
    ActionAttemptStatus.SUPERSEDED,
})


LEGAL_ACTION_ATTEMPT_TRANSITIONS = {
    ActionAttemptStatus.CREATED: frozenset({
        ActionAttemptStatus.CLAIMED,
        ActionAttemptStatus.SUPERSEDED,
    }),
    ActionAttemptStatus.CLAIMED: frozenset({
        ActionAttemptStatus.DISPATCHED,
        ActionAttemptStatus.UNKNOWN,
        ActionAttemptStatus.SUPERSEDED,
    }),
    ActionAttemptStatus.DISPATCHED: frozenset({
        ActionAttemptStatus.UNKNOWN,
        ActionAttemptStatus.CONFIRMED_APPLIED,
        ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        ActionAttemptStatus.SUPERSEDED,
    }),
    ActionAttemptStatus.UNKNOWN: frozenset({
        ActionAttemptStatus.CONFIRMED_APPLIED,
        ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        ActionAttemptStatus.SUPERSEDED,
    }),
    ActionAttemptStatus.CONFIRMED_APPLIED: frozenset(),
    ActionAttemptStatus.CONFIRMED_NOT_APPLIED: frozenset(),
    ActionAttemptStatus.SUPERSEDED: frozenset(),
}


TERMINAL_DISPATCH_CLAIM_STATUSES = frozenset({
    DispatchClaimStatus.RESOLVED,
})


LEGAL_DISPATCH_CLAIM_TRANSITIONS = {
    DispatchClaimStatus.CLAIMED: frozenset({
        DispatchClaimStatus.DISPATCHED,
        DispatchClaimStatus.STALE,
        DispatchClaimStatus.ISOLATED,
        DispatchClaimStatus.RESOLVED,
    }),
    DispatchClaimStatus.DISPATCHED: frozenset({
        DispatchClaimStatus.STALE,
        DispatchClaimStatus.ISOLATED,
        DispatchClaimStatus.RESOLVED,
    }),
    DispatchClaimStatus.STALE: frozenset({
        DispatchClaimStatus.ISOLATED,
        DispatchClaimStatus.RESOLVED,
    }),
    DispatchClaimStatus.ISOLATED: frozenset({
        DispatchClaimStatus.RESOLVED,
    }),
    DispatchClaimStatus.RESOLVED: frozenset(),
}


def transition_logical_action(
    current_status: LogicalActionStatus,
    target_status: LogicalActionStatus,
    reconciliation_performed: bool = False,
) -> LogicalActionTransitionResult:
    if current_status == target_status:
        return LogicalActionTransitionResult(status=current_status, changed=False)

    if current_status in TERMINAL_LOGICAL_ACTION_STATUSES:
        raise terminal_logical_action_transition_error(current_status, target_status)

    allowed_targets = LEGAL_LOGICAL_ACTION_TRANSITIONS.get(
        current_status,
        frozenset(),
    )
    if target_status not in allowed_targets:
        raise invalid_logical_action_transition_error(current_status, target_status)

    if (
        current_status == LogicalActionStatus.UNKNOWN
        and target_status in {
            LogicalActionStatus.CONFIRMED_APPLIED,
            LogicalActionStatus.CONFIRMED_NOT_APPLIED,
        }
        and not reconciliation_performed
    ):
        raise invalid_reconciliation_error(
            "UNKNOWN logical actions can become confirmed only through reconciliation.",
        )

    if (
        current_status == LogicalActionStatus.IN_PROGRESS
        and target_status in {
            LogicalActionStatus.CONFIRMED_APPLIED,
            LogicalActionStatus.CONFIRMED_NOT_APPLIED,
        }
        and not reconciliation_performed
    ):
        raise invalid_reconciliation_error(
            "Confirmed logical action outcomes require reconciliation.",
        )

    return LogicalActionTransitionResult(status=target_status, changed=True)


def reconcile_logical_action(
    current_status: LogicalActionStatus,
    reconciliation_outcome: ExternalActionOutcome,
) -> LogicalActionTransitionResult:
    if reconciliation_outcome == ExternalActionOutcome.UNKNOWN:
        raise invalid_reconciliation_error(
            "UNKNOWN is not a confirmed reconciliation outcome.",
        )

    if current_status in {
        LogicalActionStatus.CONFIRMED_APPLIED,
        LogicalActionStatus.CONFIRMED_NOT_APPLIED,
    }:
        expected_status = (
            LogicalActionStatus.CONFIRMED_APPLIED
            if reconciliation_outcome == ExternalActionOutcome.CONFIRMED_APPLIED
            else LogicalActionStatus.CONFIRMED_NOT_APPLIED
        )
        if current_status == expected_status:
            return LogicalActionTransitionResult(status=current_status, changed=False)
        raise confirmed_outcome_immutable_error()

    if current_status not in {
        LogicalActionStatus.IN_PROGRESS,
        LogicalActionStatus.UNKNOWN,
    }:
        raise invalid_reconciliation_error(
            "Logical action status is not eligible for reconciliation.",
        )

    target_status = (
        LogicalActionStatus.CONFIRMED_APPLIED
        if reconciliation_outcome == ExternalActionOutcome.CONFIRMED_APPLIED
        else LogicalActionStatus.CONFIRMED_NOT_APPLIED
    )
    return transition_logical_action(
        current_status,
        target_status,
        reconciliation_performed=True,
    )


def transition_action_attempt(
    current_status: ActionAttemptStatus,
    target_status: ActionAttemptStatus,
    reconciliation_performed: bool = False,
    safe_to_supersede: bool = False,
    existing_external_outcome: ExternalActionOutcome | None = None,
    target_external_outcome: ExternalActionOutcome | None = None,
) -> ActionAttemptTransitionResult:
    if current_status == target_status:
        return ActionAttemptTransitionResult(status=current_status, changed=False)

    if current_status in TERMINAL_ACTION_ATTEMPT_STATUSES:
        raise terminal_action_attempt_transition_error(current_status, target_status)

    allowed_targets = LEGAL_ACTION_ATTEMPT_TRANSITIONS.get(
        current_status,
        frozenset(),
    )
    if target_status not in allowed_targets:
        raise invalid_action_attempt_transition_error(current_status, target_status)

    if target_status == ActionAttemptStatus.SUPERSEDED and not safe_to_supersede:
        raise unsafe_attempt_supersession_error()

    if target_status in {
        ActionAttemptStatus.CONFIRMED_APPLIED,
        ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
    }:
        if not reconciliation_performed:
            raise invalid_reconciliation_error(
                "Confirmed action attempt outcomes require reconciliation.",
            )

        if target_external_outcome is None:
            raise invalid_reconciliation_error(
                "Confirmed action attempt outcomes require an external outcome.",
            )

        expected_outcome = (
            ExternalActionOutcome.CONFIRMED_APPLIED
            if target_status == ActionAttemptStatus.CONFIRMED_APPLIED
            else ExternalActionOutcome.CONFIRMED_NOT_APPLIED
        )
        if target_external_outcome != expected_outcome:
            raise invalid_reconciliation_error(
                "Attempt status and external outcome are inconsistent.",
            )

    confirmed_outcomes = {
        ExternalActionOutcome.CONFIRMED_APPLIED,
        ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    }
    if existing_external_outcome in confirmed_outcomes:
        if target_external_outcome not in {
            existing_external_outcome,
        }:
            raise confirmed_outcome_immutable_error()

    return ActionAttemptTransitionResult(status=target_status, changed=True)


def reconcile_action_attempt(
    current_status: ActionAttemptStatus,
    existing_external_outcome: ExternalActionOutcome | None,
    reconciliation_outcome: ExternalActionOutcome,
) -> ActionAttemptTransitionResult:
    if reconciliation_outcome == ExternalActionOutcome.UNKNOWN:
        raise invalid_reconciliation_error(
            "UNKNOWN is not a confirmed reconciliation outcome.",
        )

    if existing_external_outcome in {
        ExternalActionOutcome.CONFIRMED_APPLIED,
        ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    }:
        if reconciliation_outcome != existing_external_outcome:
            raise confirmed_outcome_immutable_error()
        if (
            (existing_external_outcome == ExternalActionOutcome.CONFIRMED_APPLIED
             and current_status == ActionAttemptStatus.CONFIRMED_APPLIED)
            or (
                existing_external_outcome == ExternalActionOutcome.CONFIRMED_NOT_APPLIED
                and current_status == ActionAttemptStatus.CONFIRMED_NOT_APPLIED
            )
        ):
            return ActionAttemptTransitionResult(status=current_status, changed=False)
        raise confirmed_outcome_immutable_error()

    target_status = (
        ActionAttemptStatus.CONFIRMED_APPLIED
        if reconciliation_outcome == ExternalActionOutcome.CONFIRMED_APPLIED
        else ActionAttemptStatus.CONFIRMED_NOT_APPLIED
    )
    return transition_action_attempt(
        current_status,
        target_status,
        reconciliation_performed=True,
        existing_external_outcome=existing_external_outcome,
        target_external_outcome=reconciliation_outcome,
    )


def validate_external_reconciliation_evidence(
    evidence: ExternalReconciliationEvidence,
    execution_id: str,
    logical_action_id: str,
    attempt_id: str,
    idempotency_key: str,
    payload_fingerprint: str,
) -> ExternalReconciliationEvidence:
    if evidence.execution_id != execution_id:
        raise invalid_reconciliation_error(
            "External reconciliation evidence belongs to a different execution.",
            "execution_id",
        )
    if evidence.logical_action_id != logical_action_id:
        raise invalid_reconciliation_error(
            "External reconciliation evidence belongs to a different logical action.",
            "logical_action_id",
        )
    if evidence.attempt_id != attempt_id:
        raise invalid_reconciliation_error(
            "External reconciliation evidence belongs to a different attempt.",
            "attempt_id",
        )
    if evidence.idempotency_key != idempotency_key:
        raise invalid_reconciliation_error(
            "External reconciliation evidence key does not match the attempt.",
            "idempotency_key",
        )
    if evidence.payload_fingerprint != payload_fingerprint:
        raise invalid_reconciliation_error(
            "External reconciliation evidence payload does not match the attempt.",
            "payload_fingerprint",
        )
    return evidence


def transition_dispatch_claim(
    current_status: DispatchClaimStatus,
    target_status: DispatchClaimStatus,
    resolution_evidence: ExternalActionOutcome | None = None,
    guaranteed_no_effect: bool = False,
    validated_never_dispatched: bool = False,
) -> DispatchClaimTransitionResult:
    if current_status == target_status:
        return DispatchClaimTransitionResult(status=current_status, changed=False)

    if current_status in TERMINAL_DISPATCH_CLAIM_STATUSES:
        raise terminal_dispatch_claim_transition_error(current_status, target_status)

    allowed_targets = LEGAL_DISPATCH_CLAIM_TRANSITIONS.get(
        current_status,
        frozenset(),
    )
    if target_status not in allowed_targets:
        raise invalid_dispatch_claim_transition_error(current_status, target_status)

    if target_status == DispatchClaimStatus.RESOLVED:
        valid_external_evidence = resolution_evidence in {
            ExternalActionOutcome.CONFIRMED_APPLIED,
            ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
        }
        if current_status == DispatchClaimStatus.CLAIMED:
            resolved_with_valid_evidence = (
                valid_external_evidence
                or guaranteed_no_effect
                or validated_never_dispatched
            )
        else:
            resolved_with_valid_evidence = (

                valid_external_evidence
                or guaranteed_no_effect
            )

        if not resolved_with_valid_evidence:
            raise unsafe_claim_resolution_error()

    return DispatchClaimTransitionResult(status=target_status, changed=True)


def validate_action_outcome_checkpoint_order(
    request: ActionOutcomeCheckpointRequest,
) -> ActionOutcomeCheckpointResult:
    if request.checkpoint_committed or request.execution_advanced:
        if not request.outcome_persisted:
            raise outcome_persistence_required_error()

    return ActionOutcomeCheckpointResult(
        checkpoint_allowed=request.outcome_persisted,
        execution_advance_allowed=(
            request.outcome_persisted
            and request.checkpoint_committed
        ),
    )
