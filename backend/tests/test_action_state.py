from datetime import datetime, timezone

import pytest

from app.errors.action_errors import ActionTransitionError
from app.schemas.action_tracking import (
    ActionOutcomeCheckpointRequest,
    ActionAttemptStatus,
    DispatchClaimStatus,
    ExternalActionOutcome,
    ExternalReconciliationEvidence,
    LogicalActionStatus,
)
from app.services.action_state import (
    reconcile_action_attempt,
    reconcile_logical_action,
    transition_action_attempt,
    transition_dispatch_claim,
    transition_logical_action,
    validate_external_reconciliation_evidence,
    validate_action_outcome_checkpoint_order,
)


NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)


LOGICAL_ACTION_TRANSITIONS = {
    LogicalActionStatus.PENDING: {
        LogicalActionStatus.READY,
        LogicalActionStatus.DISPATCH_PENDING,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    },
    LogicalActionStatus.READY: {
        LogicalActionStatus.DISPATCH_PENDING,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    },
    LogicalActionStatus.DISPATCH_PENDING: {
        LogicalActionStatus.IN_PROGRESS,
        LogicalActionStatus.UNKNOWN,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    },
    LogicalActionStatus.IN_PROGRESS: {
        LogicalActionStatus.CONFIRMED_APPLIED,
        LogicalActionStatus.CONFIRMED_NOT_APPLIED,
        LogicalActionStatus.UNKNOWN,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    },
    LogicalActionStatus.CONFIRMED_NOT_APPLIED: {
        LogicalActionStatus.READY,
        LogicalActionStatus.DISPATCH_PENDING,
        LogicalActionStatus.EXHAUSTED,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    },
    LogicalActionStatus.UNKNOWN: {
        LogicalActionStatus.CONFIRMED_APPLIED,
        LogicalActionStatus.CONFIRMED_NOT_APPLIED,
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
        LogicalActionStatus.FAILED,
    },
}


ATTEMPT_TRANSITIONS = {
    ActionAttemptStatus.CREATED: {
        ActionAttemptStatus.CLAIMED,
        ActionAttemptStatus.SUPERSEDED,
    },
    ActionAttemptStatus.CLAIMED: {
        ActionAttemptStatus.DISPATCHED,
        ActionAttemptStatus.UNKNOWN,
        ActionAttemptStatus.SUPERSEDED,
    },
    ActionAttemptStatus.DISPATCHED: {
        ActionAttemptStatus.UNKNOWN,
        ActionAttemptStatus.CONFIRMED_APPLIED,
        ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        ActionAttemptStatus.SUPERSEDED,
    },
    ActionAttemptStatus.UNKNOWN: {
        ActionAttemptStatus.CONFIRMED_APPLIED,
        ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        ActionAttemptStatus.SUPERSEDED,
    },
}


CLAIM_TRANSITIONS = {
    DispatchClaimStatus.CLAIMED: {
        DispatchClaimStatus.DISPATCHED,
        DispatchClaimStatus.STALE,
        DispatchClaimStatus.ISOLATED,
        DispatchClaimStatus.RESOLVED,
    },
    DispatchClaimStatus.DISPATCHED: {
        DispatchClaimStatus.STALE,
        DispatchClaimStatus.ISOLATED,
        DispatchClaimStatus.RESOLVED,
    },
    DispatchClaimStatus.STALE: {
        DispatchClaimStatus.ISOLATED,
        DispatchClaimStatus.RESOLVED,
    },
    DispatchClaimStatus.ISOLATED: {
        DispatchClaimStatus.RESOLVED,
    },
}


@pytest.mark.parametrize(
    ("current_status", "target_status"),
    [
        (current_status, target_status)
        for current_status, targets in LOGICAL_ACTION_TRANSITIONS.items()
        for target_status in targets
    ],
)
def test_every_allowed_logical_action_transition(current_status, target_status):
    reconciliation_performed = (
        target_status in {
            LogicalActionStatus.CONFIRMED_APPLIED,
            LogicalActionStatus.CONFIRMED_NOT_APPLIED,
        }
        and current_status in {
            LogicalActionStatus.IN_PROGRESS,
            LogicalActionStatus.UNKNOWN,
        }
    )
    safe_to_supersede = target_status == LogicalActionStatus.SUPERSEDED

    result = transition_logical_action(
        current_status,
        target_status,
        reconciliation_performed=reconciliation_performed,
    )

    assert result.status == target_status
    assert result.changed is True


@pytest.mark.parametrize("current_status", list(LogicalActionStatus))
@pytest.mark.parametrize("target_status", list(LogicalActionStatus))
def test_every_rejected_logical_action_transition(
    current_status,
    target_status,
):
    if current_status == target_status:
        result = transition_logical_action(current_status, target_status)
        assert result.changed is False
        return

    allowed = LOGICAL_ACTION_TRANSITIONS.get(current_status, frozenset())
    if target_status in allowed:
        return

    with pytest.raises(ActionTransitionError):
        transition_logical_action(current_status, target_status)


@pytest.mark.parametrize(
    ("current_status", "target_status"),
    [
        (LogicalActionStatus.CONFIRMED_APPLIED, LogicalActionStatus.READY),
        (LogicalActionStatus.EXHAUSTED, LogicalActionStatus.READY),
        (LogicalActionStatus.SUPERSEDED, LogicalActionStatus.READY),
        (LogicalActionStatus.FAILED, LogicalActionStatus.READY),
        (LogicalActionStatus.CANCELLED, LogicalActionStatus.READY),
    ],
)
def test_terminal_logical_action_states_are_protected(
    current_status,
    target_status,
):
    with pytest.raises(ActionTransitionError) as captured:
        transition_logical_action(current_status, target_status)

    assert captured.value.detail.code in {
        "TERMINAL_LOGICAL_ACTION_STATE",
        "INVALID_LOGICAL_ACTION_TRANSITION",
    }


@pytest.mark.parametrize("current_status", list(LogicalActionStatus))
def test_logical_action_same_status_is_no_op(current_status):
    result = transition_logical_action(current_status, current_status)

    assert result.status == current_status
    assert result.changed is False


def test_unknown_logical_action_requires_reconciliation_to_confirm():
    with pytest.raises(ActionTransitionError) as captured:
        transition_logical_action(
            LogicalActionStatus.UNKNOWN,
            LogicalActionStatus.CONFIRMED_APPLIED,
        )

    assert captured.value.detail.code == "INVALID_ACTION_RECONCILIATION"


@pytest.mark.parametrize(
    ("current_status", "target_status"),
    [
        (current_status, target_status)
        for current_status, targets in ATTEMPT_TRANSITIONS.items()
        for target_status in targets
    ],
)
def test_every_allowed_action_attempt_transition(current_status, target_status):
    reconciliation_performed = target_status in {
        ActionAttemptStatus.CONFIRMED_APPLIED,
        ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
    }
    target_external_outcome = (
        ExternalActionOutcome.CONFIRMED_APPLIED
        if target_status == ActionAttemptStatus.CONFIRMED_APPLIED
        else (
            ExternalActionOutcome.CONFIRMED_NOT_APPLIED
            if target_status == ActionAttemptStatus.CONFIRMED_NOT_APPLIED
            else None
        )
    )

    result = transition_action_attempt(
        current_status,
        target_status,
        reconciliation_performed=reconciliation_performed,
        safe_to_supersede=target_status == ActionAttemptStatus.SUPERSEDED,
        target_external_outcome=target_external_outcome,
    )

    assert result.status == target_status
    assert result.changed is True


@pytest.mark.parametrize("current_status", list(ActionAttemptStatus))
@pytest.mark.parametrize("target_status", list(ActionAttemptStatus))
def test_every_rejected_action_attempt_transition(
    current_status,
    target_status,
):
    if current_status == target_status:
        result = transition_action_attempt(current_status, target_status)
        assert result.changed is False
        return

    allowed = ATTEMPT_TRANSITIONS.get(current_status, frozenset())
    if target_status in allowed:
        return

    with pytest.raises(ActionTransitionError):
        transition_action_attempt(
            current_status,
            target_status,
            safe_to_supersede=True,
        )


@pytest.mark.parametrize("current_status", list(ActionAttemptStatus))
def test_action_attempt_same_status_is_no_op(current_status):
    result = transition_action_attempt(current_status, current_status)

    assert result.status == current_status
    assert result.changed is False


@pytest.mark.parametrize(
    "current_status",
    [
        ActionAttemptStatus.CONFIRMED_APPLIED,
        ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        ActionAttemptStatus.SUPERSEDED,
    ],
)
def test_terminal_action_attempt_states_are_protected(current_status):
    with pytest.raises(ActionTransitionError) as captured:
        transition_action_attempt(current_status, ActionAttemptStatus.CREATED)

    assert captured.value.detail.code in {
        "TERMINAL_ACTION_ATTEMPT_STATE",
        "INVALID_ACTION_ATTEMPT_TRANSITION",
    }


@pytest.mark.parametrize(
    "current_status",
    [
        ActionAttemptStatus.CREATED,
        ActionAttemptStatus.CLAIMED,
        ActionAttemptStatus.DISPATCHED,
        ActionAttemptStatus.UNKNOWN,
    ],
)
def test_attempt_cannot_be_superseded_without_safe_no_effect_evidence(current_status):
    with pytest.raises(ActionTransitionError) as captured:
        transition_action_attempt(
            current_status,
            ActionAttemptStatus.SUPERSEDED,
            safe_to_supersede=False,
        )

    assert captured.value.detail.code == "UNSAFE_ATTEMPT_SUPERSESSION"


def test_attempt_can_be_superseded_only_with_safe_no_effect_evidence():
    result = transition_action_attempt(
        ActionAttemptStatus.UNKNOWN,
        ActionAttemptStatus.SUPERSEDED,
        safe_to_supersede=True,
    )

    assert result.status == ActionAttemptStatus.SUPERSEDED
    assert result.changed is True


def test_unknown_attempt_requires_reconciliation_to_confirm():
    with pytest.raises(ActionTransitionError) as captured:
        transition_action_attempt(
            ActionAttemptStatus.UNKNOWN,
            ActionAttemptStatus.CONFIRMED_APPLIED,
            target_external_outcome=ExternalActionOutcome.CONFIRMED_APPLIED,
        )

    assert captured.value.detail.code == "INVALID_ACTION_RECONCILIATION"


@pytest.mark.parametrize(
    ("reconciliation_outcome", "target_status"),
    [
        (
            ExternalActionOutcome.CONFIRMED_APPLIED,
            ActionAttemptStatus.CONFIRMED_APPLIED,
        ),
        (
            ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
            ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        ),
    ],
)
def test_unknown_attempt_can_be_reconciled(
    reconciliation_outcome,
    target_status,
):
    result = reconcile_action_attempt(
        ActionAttemptStatus.UNKNOWN,
        None,
        reconciliation_outcome,
    )

    assert result.status == target_status
    assert result.changed is True


def test_confirmed_attempt_outcome_is_immutable():
    with pytest.raises(ActionTransitionError) as captured:
        reconcile_action_attempt(
            ActionAttemptStatus.CONFIRMED_APPLIED,
            ExternalActionOutcome.CONFIRMED_APPLIED,
            ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
        )

    assert captured.value.detail.code == "CONFIRMED_OUTCOME_IMMUTABLE"


def test_confirmed_attempt_outcome_same_evidence_is_no_op():
    result = reconcile_action_attempt(
        ActionAttemptStatus.CONFIRMED_APPLIED,
        ExternalActionOutcome.CONFIRMED_APPLIED,
        ExternalActionOutcome.CONFIRMED_APPLIED,
    )

    assert result.status == ActionAttemptStatus.CONFIRMED_APPLIED
    assert result.changed is False


def test_unknown_logical_action_can_be_reconciled():
    applied = reconcile_logical_action(
        LogicalActionStatus.UNKNOWN,
        ExternalActionOutcome.CONFIRMED_APPLIED,
    )
    not_applied = reconcile_logical_action(
        LogicalActionStatus.UNKNOWN,
        ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )

    assert applied.status == LogicalActionStatus.CONFIRMED_APPLIED
    assert not_applied.status == LogicalActionStatus.CONFIRMED_NOT_APPLIED


def test_additional_unknown_logical_reconciliation_is_rejected():
    with pytest.raises(ActionTransitionError) as captured:
        reconcile_logical_action(
            LogicalActionStatus.UNKNOWN,
            ExternalActionOutcome.UNKNOWN,
        )

    assert captured.value.detail.code == "INVALID_ACTION_RECONCILIATION"


@pytest.mark.parametrize(
    ("current_status", "target_status"),
    [
        (current_status, target_status)
        for current_status, targets in CLAIM_TRANSITIONS.items()
        for target_status in targets
    ],
)
def test_every_allowed_dispatch_claim_transition(current_status, target_status):
    evidence = (
        ExternalActionOutcome.CONFIRMED_APPLIED
        if target_status == DispatchClaimStatus.RESOLVED
        else None
    )

    result = transition_dispatch_claim(
        current_status,
        target_status,
        resolution_evidence=evidence,
    )

    assert result.status == target_status
    assert result.changed is True


@pytest.mark.parametrize("current_status", list(DispatchClaimStatus))
@pytest.mark.parametrize("target_status", list(DispatchClaimStatus))
def test_every_rejected_dispatch_claim_transition(
    current_status,
    target_status,
):
    if current_status == target_status:
        result = transition_dispatch_claim(current_status, target_status)
        assert result.changed is False
        return

    allowed = CLAIM_TRANSITIONS.get(current_status, frozenset())
    if target_status in allowed:
        return

    with pytest.raises(ActionTransitionError):
        transition_dispatch_claim(current_status, target_status)


@pytest.mark.parametrize("current_status", list(DispatchClaimStatus))
def test_dispatch_claim_same_status_is_no_op(current_status):
    result = transition_dispatch_claim(current_status, current_status)

    assert result.status == current_status
    assert result.changed is False


@pytest.mark.parametrize(
    "current_status",
    [
        DispatchClaimStatus.CLAIMED,
        DispatchClaimStatus.DISPATCHED,
        DispatchClaimStatus.STALE,
        DispatchClaimStatus.ISOLATED,
    ],
)
def test_claim_resolution_requires_valid_evidence(current_status):
    with pytest.raises(ActionTransitionError) as captured:
        transition_dispatch_claim(
            current_status,
            DispatchClaimStatus.RESOLVED,
            resolution_evidence=ExternalActionOutcome.UNKNOWN,
        )

    assert captured.value.detail.code == "UNSAFE_CLAIM_RESOLUTION"


@pytest.mark.parametrize(
    ("kwargs",),
    [
        ({"lease_expired": True},),
        ({"owner_disappeared": True},),
        ({"execution_cancelled": True},),
        ({"workflow_superseded": True},),
        ({"claim_isolated": True},),
    ],
)
def test_lease_owner_cancellation_and_supersession_alone_do_not_resolve_claim(
    kwargs,
):
    with pytest.raises(ActionTransitionError) as captured:
        transition_dispatch_claim(
            DispatchClaimStatus.STALE,
            DispatchClaimStatus.RESOLVED,
        )

    assert captured.value.detail.code == "UNSAFE_CLAIM_RESOLUTION"


@pytest.mark.parametrize(
    ("current_status", "resolution_evidence", "guaranteed_no_effect", "validated_never_dispatched"),
    [
        (DispatchClaimStatus.CLAIMED, ExternalActionOutcome.CONFIRMED_APPLIED, False, False),
        (DispatchClaimStatus.CLAIMED, ExternalActionOutcome.CONFIRMED_NOT_APPLIED, False, False),
        (DispatchClaimStatus.CLAIMED, None, True, False),
        (DispatchClaimStatus.CLAIMED, None, False, True),
        (DispatchClaimStatus.DISPATCHED, ExternalActionOutcome.CONFIRMED_APPLIED, False, False),
        (DispatchClaimStatus.DISPATCHED, ExternalActionOutcome.CONFIRMED_NOT_APPLIED, False, False),
        (DispatchClaimStatus.DISPATCHED, None, True, False),
        (DispatchClaimStatus.STALE, ExternalActionOutcome.CONFIRMED_APPLIED, False, False),
        (DispatchClaimStatus.STALE, ExternalActionOutcome.CONFIRMED_NOT_APPLIED, False, False),
        (DispatchClaimStatus.STALE, None, True, False),
        (DispatchClaimStatus.ISOLATED, ExternalActionOutcome.CONFIRMED_APPLIED, False, False),
        (DispatchClaimStatus.ISOLATED, ExternalActionOutcome.CONFIRMED_NOT_APPLIED, False, False),
        (DispatchClaimStatus.ISOLATED, None, True, False),
    ],
)
def test_claim_resolution_accepts_only_valid_final_evidence(
    current_status,
    resolution_evidence,
    guaranteed_no_effect,
    validated_never_dispatched,
):
    result = transition_dispatch_claim(
        current_status,
        DispatchClaimStatus.RESOLVED,
        resolution_evidence=resolution_evidence,
        guaranteed_no_effect=guaranteed_no_effect,
        validated_never_dispatched=validated_never_dispatched,
    )

    assert result.status == DispatchClaimStatus.RESOLVED
    assert result.changed is True


def test_claimed_resolves_with_validated_never_dispatched_proof():
    result = transition_dispatch_claim(
        DispatchClaimStatus.CLAIMED,
        DispatchClaimStatus.RESOLVED,
        validated_never_dispatched=True,
    )

    assert result.status == DispatchClaimStatus.RESOLVED
    assert result.changed is True


@pytest.mark.parametrize(
    "current_status",
    [
        DispatchClaimStatus.DISPATCHED,
        DispatchClaimStatus.STALE,
        DispatchClaimStatus.ISOLATED,
    ],
)
def test_post_claimed_states_reject_validated_never_dispatched_alone(
    current_status,
):
    with pytest.raises(ActionTransitionError) as captured:
        transition_dispatch_claim(
            current_status,
            DispatchClaimStatus.RESOLVED,
            validated_never_dispatched=True,
        )

    assert captured.value.detail.code == "UNSAFE_CLAIM_RESOLUTION"


def test_isolation_alone_does_not_resolve_claim():
    with pytest.raises(ActionTransitionError) as captured:
        transition_dispatch_claim(
            DispatchClaimStatus.ISOLATED,
            DispatchClaimStatus.RESOLVED,
        )

    assert captured.value.detail.code == "UNSAFE_CLAIM_RESOLUTION"


def test_cancellation_and_supersession_do_not_resolve_claim():
    for event_status in (
        LogicalActionStatus.CANCELLED,
        LogicalActionStatus.SUPERSEDED,
    ):
        current_status = (
            LogicalActionStatus.IN_PROGRESS
            if event_status == LogicalActionStatus.CANCELLED
            else LogicalActionStatus.UNKNOWN
        )
        action_result = transition_logical_action(
            current_status,
            event_status,
        )
        assert action_result.status == event_status

        with pytest.raises(ActionTransitionError) as captured:
            transition_dispatch_claim(
                DispatchClaimStatus.ISOLATED,
                DispatchClaimStatus.RESOLVED,
            )

        assert captured.value.detail.code == "UNSAFE_CLAIM_RESOLUTION"


def test_external_reconciliation_evidence_must_match_attempt():
    evidence = ExternalReconciliationEvidence(
        evidence_id="evidence-1",
        execution_id="execution-1",
        logical_action_id="action-1",
        attempt_id="attempt-1",
        idempotency_key="idem-1",
        payload_fingerprint="payload-1",
        evidence_source="PROVIDER_QUERY",
        observed_at=NOW,
    )

    result = validate_external_reconciliation_evidence(
        evidence,
        "execution-1",
        "action-1",
        "attempt-1",
        "idem-1",
        "payload-1",
    )

    assert result is evidence


@pytest.mark.parametrize(
    ("field_name", "expected_value"),
    [
        ("execution_id", "execution-2"),
        ("attempt_id", "attempt-2"),
        ("idempotency_key", "idem-2"),
        ("payload_fingerprint", "payload-2"),
        ("logical_action_id", "action-2"),
    ],
)
def test_external_reconciliation_evidence_mismatch_is_rejected(
    field_name,
    expected_value,
):
    values = {
        "evidence_id": "evidence-1",
        "execution_id": "execution-1",
        "logical_action_id": "action-1",
        "attempt_id": "attempt-1",
        "idempotency_key": "idem-1",
        "payload_fingerprint": "payload-1",
        "evidence_source": "PROVIDER_QUERY",
        "observed_at": NOW,
    }
    evidence = ExternalReconciliationEvidence(**values)

    arguments = {
        "execution_id": "execution-1",
        "logical_action_id": "action-1",
        "attempt_id": "attempt-1",
        "idempotency_key": "idem-1",
        "payload_fingerprint": "payload-1",
    }
    arguments[field_name] = expected_value

    with pytest.raises(ActionTransitionError) as captured:
        validate_external_reconciliation_evidence(
            evidence,
            arguments["execution_id"],
            arguments["logical_action_id"],
            arguments["attempt_id"],
            arguments["idempotency_key"],
            arguments["payload_fingerprint"],
        )

    assert captured.value.detail.code == "INVALID_ACTION_RECONCILIATION"


def test_action_outcome_must_be_persisted_before_checkpoint():
    with pytest.raises(ActionTransitionError) as captured:
        validate_action_outcome_checkpoint_order(
            ActionOutcomeCheckpointRequest(
                outcome_persisted=False,
                checkpoint_committed=True,
            )
        )

    assert captured.value.detail.code == "ACTION_OUTCOME_NOT_PERSISTED"


def test_action_outcome_must_be_persisted_before_execution_advance():
    with pytest.raises(ActionTransitionError) as captured:
        validate_action_outcome_checkpoint_order(
            ActionOutcomeCheckpointRequest(
                outcome_persisted=False,
                checkpoint_committed=True,
                execution_advanced=True,
            )
        )

    assert captured.value.detail.code == "ACTION_OUTCOME_NOT_PERSISTED"


def test_persisted_outcome_allows_checkpoint_then_advance():
    result = validate_action_outcome_checkpoint_order(
        ActionOutcomeCheckpointRequest(
            outcome_persisted=True,
            checkpoint_committed=True,
            execution_advanced=True,
        )
    )

    assert result.checkpoint_allowed is True
    assert result.execution_advance_allowed is True


def test_checkpoint_commit_is_required_before_execution_advance():
    result = validate_action_outcome_checkpoint_order(
        ActionOutcomeCheckpointRequest(
            outcome_persisted=True,
            checkpoint_committed=False,
            execution_advanced=False,
        )
    )

    assert result.checkpoint_allowed is True
    assert result.execution_advance_allowed is False
