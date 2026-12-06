from datetime import datetime, timedelta, timezone

import pytest

from app.errors.action_errors import ActionTransitionError
from app.schemas.action_tracking import (
    ActionAttempt,
    ActionAttemptIdempotencyRequest,
    ActionAttemptStatus,
    DispatchClaim,
    DispatchClaimStatus,
    ExternalActionOutcome,
    LogicalAction,
    LogicalActionStatus,
    RetryAuthorization,
    SafeRetryValidationRequest,
)
from app.schemas.execution import ExecutionStatus
from app.services.action_idempotency import (
    validate_action_attempt_idempotency,
    validate_action_attempt_idempotency_request,
    validate_duplicate_attempt,
    validate_idempotency_key,
    validate_retry_attempt,
    validate_safe_retry_authorization,
)


NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)


def create_attempt(**overrides):
    values = {
        "attempt_id": "attempt-1",
        "logical_action_id": "action-1",
        "execution_id": "execution-1",
        "attempt_sequence": 1,
        "idempotency_key": "idem-action-1-attempt-1",
        "payload_fingerprint": "payload-fingerprint",
        "status": ActionAttemptStatus.CREATED,
        "created_at": NOW,
    }
    values.update(overrides)
    return ActionAttempt(**values)


def create_claim(**overrides):
    values = {
        "dispatch_claim_id": "claim-1",
        "execution_id": "execution-1",
        "logical_action_id": "action-1",
        "attempt_id": "attempt-1",
        "idempotency_key": "idem-action-1-attempt-1",
        "status": DispatchClaimStatus.RESOLVED,
        "owner_id": "dispatcher-1",
        "fencing_token": 1,
        "claimed_at": NOW,
        "lease_expires_at": NOW,
        "resolved_at": NOW,
    }
    values.update(overrides)
    return DispatchClaim(**values)


def create_retry_authorization(**overrides):
    values = {
        "retry_authorization_id": "retry-auth-1",
        "execution_id": "execution-1",
        "logical_action_id": "action-1",
        "previous_attempt_id": "attempt-1",
        "authorization_reason": "Confirmed not applied",
        "authorization_evidence_reference": "evidence-1",
        "authorized_at": NOW,
    }
    values.update(overrides)
    return RetryAuthorization(**values)


def create_logical_action(**overrides):
    values = {
        "logical_action_id": "action-1",
        "execution_id": "execution-1",
        "step_sequence": 3,
        "node_id": "deploy-1",
        "loop_node_id": None,
        "loop_iteration": None,
        "branch_source_port": "out",
        "branch_target_port": "in",
        "branch_context": "normal",
        "action_slot_ordinal": 1,
        "action_slot_key": "deploy-1:1",
        "action_type": "DEPLOY_ARMY",
        "payload_fingerprint": "payload-fingerprint",
        "status": LogicalActionStatus.CONFIRMED_NOT_APPLIED,
        "created_at": NOW,
        "updated_at": NOW,
    }
    values.update(overrides)
    return LogicalAction(**values)


def test_valid_first_attempt():
    attempt = create_attempt()

    result = validate_action_attempt_idempotency(
        attempt,
        existing_attempt=None,
        key_lookup_performed=True,
    )

    assert result.duplicate is False
    assert result.dispatch_allowed is True
    assert result.attempt is attempt


def test_new_attempt_is_rejected_when_key_lookup_was_not_performed():
    attempt = create_attempt()

    with pytest.raises(ActionTransitionError) as captured:
        validate_action_attempt_idempotency(
            attempt,
            existing_attempt=None,
            key_lookup_performed=False,
        )

    assert captured.value.detail.code == "IDEMPOTENCY_LOOKUP_REQUIRED"


def test_missing_lookup_result_is_accepted_after_lookup_was_performed():
    attempt = create_attempt()

    result = validate_action_attempt_idempotency(
        attempt,
        existing_attempt=None,
        key_lookup_performed=True,
    )

    assert result.duplicate is False
    assert result.dispatch_allowed is True
    assert result.attempt is attempt


def test_explicit_lookup_request_rejects_unchecked_new_attempt():
    attempt = create_attempt()
    request = ActionAttemptIdempotencyRequest(
        key_lookup_performed=False,
        requested_attempt=attempt,
        existing_attempt=None,
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_action_attempt_idempotency_request(request)

    assert captured.value.detail.code == "IDEMPOTENCY_LOOKUP_REQUIRED"


def test_explicit_lookup_request_returns_exact_duplicate():
    existing = create_attempt(status=ActionAttemptStatus.DISPATCHED)
    request = ActionAttemptIdempotencyRequest(
        key_lookup_performed=True,
        requested_attempt=create_attempt(status=ActionAttemptStatus.DISPATCHED),
        existing_attempt=existing,
    )

    result = validate_action_attempt_idempotency_request(request)

    assert result.duplicate is True
    assert result.dispatch_allowed is False
    assert result.attempt is existing


@pytest.mark.parametrize("key", ["", " ", "\t\n"])
def test_empty_or_whitespace_idempotency_key_is_rejected(key):
    with pytest.raises(ActionTransitionError) as captured:
        validate_idempotency_key("execution-1", key)

    assert captured.value.detail.code == "INVALID_IDEMPOTENCY_KEY"


def test_idempotency_key_requires_execution_scope():
    with pytest.raises(ActionTransitionError) as captured:
        validate_idempotency_key("", "idem-1")

    assert captured.value.detail.code == "IDEMPOTENCY_KEY_CONFLICT"


def test_exact_duplicate_request_reuses_existing_attempt():
    existing = create_attempt(status=ActionAttemptStatus.DISPATCHED)
    duplicate = create_attempt(status=ActionAttemptStatus.DISPATCHED)

    result = validate_action_attempt_idempotency(
        duplicate,
        existing_attempt=existing,
        key_lookup_performed=True,
    )

    assert result.duplicate is True
    assert result.dispatch_allowed is False
    assert result.attempt is existing


def test_same_key_with_different_fingerprint_is_conflict():
    existing = create_attempt(payload_fingerprint="fingerprint-a")
    requested = create_attempt(payload_fingerprint="fingerprint-b")

    with pytest.raises(ActionTransitionError) as captured:
        validate_action_attempt_idempotency(
            requested,
            existing_attempt=existing,
            key_lookup_performed=True,
        )

    assert captured.value.detail.code == "IDEMPOTENCY_KEY_CONFLICT"
    assert captured.value.detail.field == "payload_fingerprint"


def test_same_key_reused_by_another_attempt_is_conflict():
    existing = create_attempt(attempt_id="attempt-1")
    requested = create_attempt(attempt_id="attempt-2")

    with pytest.raises(ActionTransitionError) as captured:
        validate_action_attempt_idempotency(
            requested,
            existing_attempt=existing,
            key_lookup_performed=True,
        )

    assert captured.value.detail.code == "IDEMPOTENCY_KEY_CONFLICT"
    assert captured.value.detail.field == "attempt_id"


def test_same_key_reused_by_another_logical_action_is_conflict():
    existing = create_attempt(logical_action_id="action-1")
    requested = create_attempt(logical_action_id="action-2")

    with pytest.raises(ActionTransitionError) as captured:
        validate_action_attempt_idempotency(
            requested,
            existing_attempt=existing,
            key_lookup_performed=True,
        )

    assert captured.value.detail.code == "IDEMPOTENCY_KEY_CONFLICT"
    assert captured.value.detail.field == "logical_action_id"


def test_same_key_reused_by_another_execution_is_conflict():
    existing = create_attempt(execution_id="execution-1")
    requested = create_attempt(execution_id="execution-2")

    with pytest.raises(ActionTransitionError) as captured:
        validate_duplicate_attempt(requested, existing)

    assert captured.value.detail.code == "IDEMPOTENCY_KEY_CONFLICT"
    assert captured.value.detail.field == "execution_id"


def test_attempt_sequence_conflict_is_rejected():
    existing = create_attempt(attempt_sequence=1)
    requested = create_attempt(
        attempt_sequence=2,
        retry_authorization_id="retry-auth-1",
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_duplicate_attempt(requested, existing)

    assert captured.value.detail.code == "DUPLICATE_ATTEMPT_CONFLICT"


def test_valid_retry_with_new_attempt_and_key():
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
        dispatched_at=NOW,
        outcome_resolved_at=NOW,
    )
    claim = create_claim()
    authorization = create_retry_authorization()
    retry = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
        status=ActionAttemptStatus.CREATED,
    )

    result = validate_retry_attempt(
        previous,
        claim,
        retry,
        authorization,
        [],
    )

    assert result is retry


def test_retry_without_authorization_is_rejected():
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    claim = create_claim()
    retry = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
        status=ActionAttemptStatus.CREATED,
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(previous, claim, retry, None, [])

    assert captured.value.detail.code == "RETRY_NOT_AUTHORIZED"


def test_retry_after_unknown_is_rejected():
    previous = create_attempt(
        status=ActionAttemptStatus.UNKNOWN,
        external_outcome=ExternalActionOutcome.UNKNOWN,
    )
    claim = create_claim(status=DispatchClaimStatus.ISOLATED)
    authorization = create_retry_authorization()
    retry = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(previous, claim, retry, authorization, [])

    assert captured.value.detail.code == "RETRY_NOT_AUTHORIZED"


def test_retry_must_use_new_attempt_id_and_key():
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    claim = create_claim()
    authorization = create_retry_authorization()

    retry_with_old_id = create_attempt(
        attempt_sequence=2,
        retry_authorization_id="retry-auth-1",
        idempotency_key="idem-action-1-attempt-2",
    )
    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(previous, claim, retry_with_old_id, authorization, [])

    assert captured.value.detail.code == "INVALID_RETRY_ATTEMPT"

    retry_with_old_key = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        retry_authorization_id="retry-auth-1",
    )
    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(previous, claim, retry_with_old_key, authorization, [])

    assert captured.value.detail.code == "INVALID_RETRY_ATTEMPT"


def test_retry_requires_resolved_claim_and_no_unresolved_claim():
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    authorization = create_retry_authorization()
    retry = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )

    unresolved_previous_claim = create_claim(status=DispatchClaimStatus.DISPATCHED)
    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(
            previous,
            unresolved_previous_claim,
            retry,
            authorization,
            [],
        )
    assert captured.value.detail.code == "INVALID_RETRY_ATTEMPT"

    resolved_claim = create_claim(status=DispatchClaimStatus.RESOLVED)
    unresolved_claim = create_claim(
        dispatch_claim_id="claim-2",
        attempt_id="attempt-2",
        idempotency_key="idem-action-1-attempt-2",
        status=DispatchClaimStatus.ISOLATED,
    )
    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(
            previous,
            resolved_claim,
            retry,
            authorization,
            [resolved_claim, unresolved_claim],
        )
    assert captured.value.detail.code == "UNRESOLVED_DISPATCH_CLAIM"


def test_retry_requires_same_logical_action_payload_and_incremented_sequence():
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    claim = create_claim()
    authorization = create_retry_authorization()

    wrong_action = create_attempt(
        logical_action_id="action-2",
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )
    with pytest.raises(ActionTransitionError):
        validate_retry_attempt(previous, claim, wrong_action, authorization)

    wrong_payload = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        payload_fingerprint="different-payload",
        retry_authorization_id="retry-auth-1",
    )
    with pytest.raises(ActionTransitionError):
        validate_retry_attempt(previous, claim, wrong_payload, authorization)

    wrong_sequence = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=3,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )
    with pytest.raises(ActionTransitionError):
        validate_retry_attempt(previous, claim, wrong_sequence, authorization)


@pytest.mark.parametrize(
    ("overrides", "field_name"),
    [
        ({"execution_id": "execution-2"}, "execution"),
        ({"logical_action_id": "action-2"}, "logical action"),
        ({"previous_attempt_id": "attempt-2"}, "previous attempt"),
    ],
)
def test_retry_authorization_identity_mismatch_is_rejected(overrides, field_name):
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    claim = create_claim()
    retry = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )
    authorization = create_retry_authorization(**overrides)

    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(previous, claim, retry, authorization, [])

    assert captured.value.detail.code == "RETRY_NOT_AUTHORIZED"
    assert field_name in captured.value.detail.message


def test_retry_authorization_must_be_current():
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    claim = create_claim()
    retry = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )

    expired = create_retry_authorization(
        expires_at=NOW - timedelta(seconds=1),
    )
    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(
            previous,
            claim,
            retry,
            expired,
            [],
            NOW,
        )
    assert captured.value.detail.code == "RETRY_NOT_AUTHORIZED"

    future = create_retry_authorization(
        authorized_at=NOW + timedelta(seconds=1),
    )
    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(
            previous,
            claim,
            retry,
            future,
            [],
            NOW,
        )
    assert captured.value.detail.code == "RETRY_NOT_AUTHORIZED"


def test_retry_requires_complete_execution_claim_snapshot():
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    claim = create_claim()
    authorization = create_retry_authorization()
    retry = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(previous, claim, retry, authorization)

    assert captured.value.detail.code == "DISPATCH_CLAIM_SNAPSHOT_REQUIRED"


@pytest.mark.parametrize(
    "claim_status",
    [
        DispatchClaimStatus.CLAIMED,
        DispatchClaimStatus.DISPATCHED,
        DispatchClaimStatus.STALE,
        DispatchClaimStatus.ISOLATED,
    ],
)
def test_retry_rejects_every_unresolved_claim_state(claim_status):
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    resolved_claim = create_claim(status=DispatchClaimStatus.RESOLVED)
    authorization = create_retry_authorization()
    retry = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )
    unresolved_claim = create_claim(
        dispatch_claim_id=f"claim-{claim_status.value.lower()}",
        attempt_id="attempt-2",
        idempotency_key="idem-action-1-attempt-2",
        status=claim_status,
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(
            previous,
            resolved_claim,
            retry,
            authorization,
            [resolved_claim, unresolved_claim],
        )

    assert captured.value.detail.code == "UNRESOLVED_DISPATCH_CLAIM"


def test_retry_rejects_claim_snapshot_from_another_execution():
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    resolved_claim = create_claim(status=DispatchClaimStatus.RESOLVED)
    authorization = create_retry_authorization()
    retry = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )
    other_execution_claim = create_claim(
        dispatch_claim_id="claim-other-execution",
        execution_id="execution-2",
        status=DispatchClaimStatus.RESOLVED,
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_retry_attempt(
            previous,
            resolved_claim,
            retry,
            authorization,
            [resolved_claim, other_execution_claim],
        )

    assert captured.value.detail.code == "UNRESOLVED_DISPATCH_CLAIM"


def create_safe_retry_request(**overrides):
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
        dispatched_at=NOW,
        outcome_resolved_at=NOW,
    )
    claim = create_claim(status=DispatchClaimStatus.RESOLVED)
    retry = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
        status=ActionAttemptStatus.CREATED,
    )
    values = {
        "logical_action": create_logical_action(),
        "previous_attempt": previous,
        "previous_claim": claim,
        "new_attempt": retry,
        "retry_authorization": create_retry_authorization(),
        "execution_claim_snapshot": [claim],
        "attempt_history": [previous],
        "maximum_attempts": 3,
        "execution_status": ExecutionStatus.RUNNING,
        "checkpoint_safe_for_retry": True,
        "lease_fencing_valid": True,
        "key_lookup_performed": True,
        "existing_attempt": None,
        "validation_time": NOW,
    }
    values.update(overrides)
    return SafeRetryValidationRequest(**values)


def test_valid_safe_retry_authorization():
    request = create_safe_retry_request()

    result = validate_safe_retry_authorization(request)

    assert result.accepted is True
    assert result.duplicate is False
    assert result.retry_attempt is request.new_attempt


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"retry_authorization": None}, "RETRY_NOT_AUTHORIZED"),
        ({"execution_status": ExecutionStatus.PAUSED}, "UNSAFE_EXECUTION_STATE"),
        ({"checkpoint_safe_for_retry": False}, "UNSAFE_CHECKPOINT_STATE"),
        ({"lease_fencing_valid": False}, "INVALID_LEASE_FENCING"),
        ({"maximum_attempts": 1}, "MAXIMUM_ATTEMPTS_EXCEEDED"),
        ({"attempt_history": []}, "INVALID_RETRY_ATTEMPT"),
        ({"key_lookup_performed": False}, "IDEMPOTENCY_LOOKUP_REQUIRED"),
    ],
)
def test_safe_retry_rejection_conditions(overrides, code):
    request = create_safe_retry_request(**overrides)

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == code


def test_safe_retry_rejects_expired_authorization():
    authorization = create_retry_authorization(
        expires_at=NOW - timedelta(seconds=1),
    )
    request = create_safe_retry_request(retry_authorization=authorization)

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "RETRY_NOT_AUTHORIZED"


def test_safe_retry_rejects_mismatched_authorization_identity():
    authorization = create_retry_authorization(
        logical_action_id="action-2",
    )
    request = create_safe_retry_request(retry_authorization=authorization)

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "RETRY_NOT_AUTHORIZED"


def test_safe_retry_rejects_unknown_outcome():
    previous = request_previous = create_attempt(
        status=ActionAttemptStatus.UNKNOWN,
        external_outcome=ExternalActionOutcome.UNKNOWN,
    )
    request = create_safe_retry_request(previous_attempt=previous)

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "RETRY_NOT_AUTHORIZED"


@pytest.mark.parametrize(
    "claim_status",
    [
        DispatchClaimStatus.CLAIMED,
        DispatchClaimStatus.DISPATCHED,
        DispatchClaimStatus.STALE,
        DispatchClaimStatus.ISOLATED,
    ],
)
def test_safe_retry_rejects_unresolved_execution_claims(claim_status):
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    resolved_claim = create_claim(status=DispatchClaimStatus.RESOLVED)
    unresolved_claim = create_claim(
        dispatch_claim_id=f"claim-{claim_status.value.lower()}",
        attempt_id="attempt-2",
        idempotency_key="idem-action-1-attempt-2",
        status=claim_status,
    )
    request = create_safe_retry_request(
        previous_attempt=previous,
        previous_claim=resolved_claim,
        execution_claim_snapshot=[resolved_claim, unresolved_claim],
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "UNRESOLVED_DISPATCH_CLAIM"


def test_safe_retry_rejects_previous_claim_not_resolved():
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    unresolved_claim = create_claim(status=DispatchClaimStatus.DISPATCHED)
    request = create_safe_retry_request(
        previous_attempt=previous,
        previous_claim=unresolved_claim,
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "INVALID_RETRY_ATTEMPT"


def test_safe_retry_rejects_action_slot_or_logical_action_mismatch():
    request = create_safe_retry_request(
        logical_action=create_logical_action(logical_action_id="action-2"),
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "INVALID_ACTION_SLOT"


def test_safe_retry_duplicate_attempt_is_not_dispatchable():
    existing = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )
    request = create_safe_retry_request(existing_attempt=existing)

    result = validate_safe_retry_authorization(request)

    assert result.accepted is False
    assert result.duplicate is True
    assert result.retry_attempt is existing


def test_safe_retry_rejects_duplicate_attempt_ids_in_history():
    first = create_attempt(
        attempt_id="attempt-1",
        attempt_sequence=1,
        idempotency_key="idem-action-1-attempt-1",
    )
    duplicate_id = create_attempt(
        attempt_id="attempt-1",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )
    previous = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    request = create_safe_retry_request(
        previous_attempt=previous,
        attempt_history=[first, previous, duplicate_id],
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "INVALID_RETRY_ATTEMPT"


def test_safe_retry_rejects_duplicate_attempt_sequences_in_history():
    first = create_attempt(
        attempt_id="attempt-1",
        attempt_sequence=1,
        idempotency_key="idem-action-1-attempt-1",
    )
    duplicate_sequence = create_attempt(
        attempt_id="attempt-duplicate-sequence",
        attempt_sequence=1,
        idempotency_key="idem-action-1-duplicate-sequence",
    )
    request = create_safe_retry_request(
        attempt_history=[first, duplicate_sequence],
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "INVALID_RETRY_ATTEMPT"


def test_safe_retry_rejects_discontinuous_attempt_sequences():
    previous = create_attempt(
        attempt_id="attempt-3",
        attempt_sequence=3,
        idempotency_key="idem-action-1-attempt-3",
        retry_authorization_id="retry-auth-2",
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    first = create_attempt(
        attempt_id="attempt-1",
        attempt_sequence=1,
        idempotency_key="idem-action-1-attempt-1",
    )
    request = create_safe_retry_request(
        previous_attempt=previous,
        attempt_history=[first, previous],
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "INVALID_RETRY_ATTEMPT"


def test_safe_retry_rejects_previous_attempt_not_latest():
    previous = create_attempt(
        attempt_id="attempt-1",
        attempt_sequence=1,
        idempotency_key="idem-action-1-attempt-1",
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    later = create_attempt(
        attempt_id="attempt-2",
        attempt_sequence=2,
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    )
    request = create_safe_retry_request(
        previous_attempt=previous,
        attempt_history=[previous, later],
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "INVALID_RETRY_ATTEMPT"


def test_safe_retry_rejects_new_attempt_id_in_history():
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    request = create_safe_retry_request(
        previous_attempt=previous,
        new_attempt=create_attempt(
            attempt_id="attempt-1",
            attempt_sequence=2,
            idempotency_key="idem-action-1-attempt-2",
            retry_authorization_id="retry-auth-1",
        ),
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "INVALID_RETRY_ATTEMPT"


def test_safe_retry_rejects_new_idempotency_key_in_history():
    previous = create_attempt(
        status=ActionAttemptStatus.CONFIRMED_NOT_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_NOT_APPLIED,
    )
    request = create_safe_retry_request(
        previous_attempt=previous,
        new_attempt=create_attempt(
            attempt_id="attempt-2",
            attempt_sequence=2,
            idempotency_key="idem-action-1-attempt-1",
            retry_authorization_id="retry-auth-1",
        ),
    )

    with pytest.raises(ActionTransitionError) as captured:
        validate_safe_retry_authorization(request)

    assert captured.value.detail.code == "INVALID_RETRY_ATTEMPT"
