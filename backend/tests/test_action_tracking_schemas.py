from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.schemas.action_tracking import (
    ActionAttempt,
    ActionAttemptStatus,
    DispatchClaim,
    DispatchClaimStatus,
    ExternalActionOutcome,
    ExternalReconciliationEvidence,
    LogicalAction,
    LogicalActionStatus,
    RetryAuthorization,
)


NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)


def logical_action_kwargs(**overrides):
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
        "status": LogicalActionStatus.PENDING,
        "created_at": NOW,
        "updated_at": NOW,
    }
    values.update(overrides)
    return values


def action_attempt_kwargs(**overrides):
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
    return values


def dispatch_claim_kwargs(**overrides):
    values = {
        "dispatch_claim_id": "claim-1",
        "execution_id": "execution-1",
        "logical_action_id": "action-1",
        "attempt_id": "attempt-1",
        "idempotency_key": "idem-action-1-attempt-1",
        "status": DispatchClaimStatus.CLAIMED,
        "owner_id": "dispatcher-1",
        "fencing_token": 1,
        "claimed_at": NOW,
        "lease_expires_at": NOW,
    }
    values.update(overrides)
    return values


def retry_authorization_kwargs(**overrides):
    values = {
        "retry_authorization_id": "retry-auth-1",
        "execution_id": "execution-1",
        "logical_action_id": "action-1",
        "previous_attempt_id": "attempt-1",
        "authorization_reason": "Confirmed not applied",
        "authorized_at": NOW,
    }
    values.update(overrides)
    return values


def reconciliation_evidence_kwargs(**overrides):
    values = {
        "evidence_id": "evidence-1",
        "execution_id": "execution-1",
        "logical_action_id": "action-1",
        "attempt_id": "attempt-1",
        "idempotency_key": "idem-action-1-attempt-1",
        "payload_fingerprint": "payload-fingerprint",
        "evidence_source": "PROVIDER_QUERY",
        "observed_at": NOW,
    }
    values.update(overrides)
    return values


def test_valid_logical_action_construction():
    action = LogicalAction(**logical_action_kwargs())

    assert action.logical_action_id == "action-1"
    assert action.status == LogicalActionStatus.PENDING
    assert action.loop_iteration is None


def test_valid_action_attempt_construction():
    attempt = ActionAttempt(**action_attempt_kwargs(
        status=ActionAttemptStatus.CONFIRMED_APPLIED,
        external_outcome=ExternalActionOutcome.CONFIRMED_APPLIED,
        dispatched_at=NOW,
        outcome_resolved_at=NOW,
    ))

    assert attempt.attempt_sequence == 1
    assert attempt.status == ActionAttemptStatus.CONFIRMED_APPLIED
    assert attempt.external_outcome == ExternalActionOutcome.CONFIRMED_APPLIED


def test_initial_action_attempt_does_not_require_retry_authorization():
    attempt = ActionAttempt(**action_attempt_kwargs(
        attempt_sequence=1,
        retry_authorization_id=None,
    ))

    assert attempt.retry_authorization_id is None


def test_subsequent_action_attempt_requires_retry_authorization():
    attempt = ActionAttempt(**action_attempt_kwargs(
        attempt_sequence=2,
        attempt_id="attempt-2",
        idempotency_key="idem-action-1-attempt-2",
        retry_authorization_id="retry-auth-1",
    ))

    assert attempt.attempt_sequence == 2
    assert attempt.retry_authorization_id == "retry-auth-1"


def test_subsequent_action_attempt_rejects_missing_retry_authorization():
    with pytest.raises(ValidationError) as captured:
        ActionAttempt(**action_attempt_kwargs(
            attempt_sequence=2,
            retry_authorization_id=None,
        ))

    assert "retry_authorization_id" in str(captured.value)


def test_valid_dispatch_claim_construction():
    claim = DispatchClaim(**dispatch_claim_kwargs(
        status=DispatchClaimStatus.ISOLATED,
        isolated_at=NOW,
    ))

    assert claim.status == DispatchClaimStatus.ISOLATED
    assert claim.fencing_token == 1


def test_valid_retry_authorization_construction():
    authorization = RetryAuthorization(**retry_authorization_kwargs(
        authorization_evidence_reference="evidence-1",
        expires_at=NOW,
    ))

    assert authorization.previous_attempt_id == "attempt-1"
    assert authorization.authorization_evidence_reference == "evidence-1"


def test_valid_external_reconciliation_evidence_construction():
    evidence = ExternalReconciliationEvidence(**reconciliation_evidence_kwargs(
        provider_reference="provider-operation-1",
        evidence_details={"state": "NOT_APPLIED"},
    ))

    assert evidence.provider_reference == "provider-operation-1"
    assert evidence.evidence_details == {"state": "NOT_APPLIED"}


@pytest.mark.parametrize(
    ("schema_factory", "field_name"),
    [
        (lambda: LogicalAction(**logical_action_kwargs(logical_action_id="")),
         "logical_action_id"),
        (lambda: ActionAttempt(**action_attempt_kwargs(attempt_id="")),
         "attempt_id"),
        (lambda: DispatchClaim(**dispatch_claim_kwargs(owner_id="")),
         "owner_id"),
        (lambda: RetryAuthorization(**retry_authorization_kwargs(retry_authorization_id="")),
         "retry_authorization_id"),
        (lambda: ExternalReconciliationEvidence(**reconciliation_evidence_kwargs(evidence_id="")),
         "evidence_id"),
    ],
)
def test_empty_identity_fields_are_rejected(schema_factory, field_name):
    with pytest.raises(ValidationError) as captured:
        schema_factory()

    assert field_name in str(captured.value)


@pytest.mark.parametrize("field_name", [
    "execution_id",
    "logical_action_id",
    "node_id",
])
def test_empty_required_action_identity_fields_are_rejected(field_name):
    with pytest.raises(ValidationError):
        LogicalAction(**logical_action_kwargs(**{field_name: ""}))


@pytest.mark.parametrize(
    ("schema_factory", "field_name"),
    [
        (lambda: LogicalAction(**logical_action_kwargs(logical_action_id="   \t")),
         "logical_action_id"),
        (lambda: LogicalAction(**logical_action_kwargs(execution_id="\n")),
         "execution_id"),
        (lambda: LogicalAction(**logical_action_kwargs(action_slot_key="  ")),
         "action_slot_key"),
        (lambda: LogicalAction(**logical_action_kwargs(action_type=" \t ")),
         "action_type"),
        (lambda: LogicalAction(**logical_action_kwargs(payload_fingerprint="")),
         "payload_fingerprint"),
        (lambda: ActionAttempt(**action_attempt_kwargs(attempt_id="   ")),
         "attempt_id"),
        (lambda: ActionAttempt(**action_attempt_kwargs(idempotency_key="")),
         "idempotency_key"),
        (lambda: ActionAttempt(**action_attempt_kwargs(payload_fingerprint="  ")),
         "payload_fingerprint"),
        (lambda: DispatchClaim(**dispatch_claim_kwargs(dispatch_claim_id="")),
         "dispatch_claim_id"),
        (lambda: DispatchClaim(**dispatch_claim_kwargs(idempotency_key="   ")),
         "idempotency_key"),
        (lambda: DispatchClaim(**dispatch_claim_kwargs(owner_id="\t")),
         "owner_id"),
        (lambda: RetryAuthorization(**retry_authorization_kwargs(
            authorization_reason="   ",
        )),
         "authorization_reason"),
        (lambda: RetryAuthorization(**retry_authorization_kwargs(
            authorization_evidence_reference=" ",
        )),
         "authorization_evidence_reference"),
        (lambda: ExternalReconciliationEvidence(
            **reconciliation_evidence_kwargs(idempotency_key=""),
        ),
         "idempotency_key"),
        (lambda: ExternalReconciliationEvidence(
            **reconciliation_evidence_kwargs(evidence_source="  "),
        ),
         "evidence_source"),
        (lambda: ExternalReconciliationEvidence(
            **reconciliation_evidence_kwargs(payload_fingerprint="\t"),
        ),
         "payload_fingerprint"),
        (lambda: ExternalReconciliationEvidence(
            **reconciliation_evidence_kwargs(provider_reference=" "),
        ),
         "provider_reference"),
    ],
)
def test_whitespace_and_empty_required_strings_are_rejected(schema_factory, field_name):
    with pytest.raises(ValidationError) as captured:
        schema_factory()

    assert field_name in str(captured.value)


@pytest.mark.parametrize("sequence", [0, -1])
def test_attempt_sequence_must_be_positive(sequence):
    with pytest.raises(ValidationError):
        ActionAttempt(**action_attempt_kwargs(attempt_sequence=sequence))


@pytest.mark.parametrize("ordinal", [0, -1])
def test_action_slot_ordinal_must_be_positive(ordinal):
    with pytest.raises(ValidationError):
        LogicalAction(**logical_action_kwargs(action_slot_ordinal=ordinal))


@pytest.mark.parametrize("fencing_token", [0, -1])
def test_fencing_token_must_be_positive(fencing_token):
    with pytest.raises(ValidationError):
        DispatchClaim(**dispatch_claim_kwargs(fencing_token=fencing_token))


@pytest.mark.parametrize(
    ("schema_factory", "field_name"),
    [
        (lambda: LogicalAction(**logical_action_kwargs(status="INVALID")),
         "status"),
        (lambda: ActionAttempt(**action_attempt_kwargs(status="INVALID")),
         "status"),
        (lambda: DispatchClaim(**dispatch_claim_kwargs(status="INVALID")),
         "status"),
        (lambda: ActionAttempt(**action_attempt_kwargs(external_outcome="INVALID")),
         "external_outcome"),
    ],
)
def test_invalid_enum_values_are_rejected(schema_factory, field_name):
    with pytest.raises(ValidationError) as captured:
        schema_factory()

    assert field_name in str(captured.value)


def test_optional_fields_can_be_missing():
    action = LogicalAction(**logical_action_kwargs())
    attempt = ActionAttempt(**action_attempt_kwargs())
    claim = DispatchClaim(**dispatch_claim_kwargs())
    authorization = RetryAuthorization(**retry_authorization_kwargs())
    evidence = ExternalReconciliationEvidence(**reconciliation_evidence_kwargs())

    assert action.loop_iteration is None
    assert action.terminal_at is None
    assert action.terminal_reason is None
    assert attempt.external_outcome is None
    assert attempt.dispatched_at is None
    assert attempt.retry_authorization_id is None
    assert claim.resolved_at is None
    assert claim.isolated_at is None
    assert authorization.authorization_evidence_reference is None
    assert authorization.expires_at is None
    assert evidence.provider_reference is None
    assert evidence.evidence_details == {}


def test_valid_optional_string_fields_are_preserved():
    action = LogicalAction(**logical_action_kwargs(
        terminal_reason="Recovery supersession",
    ))
    attempt = ActionAttempt(**action_attempt_kwargs(
        retry_authorization_id="retry-auth-1",
    ))
    authorization = RetryAuthorization(**retry_authorization_kwargs(
        authorization_evidence_reference="evidence-1",
    ))
    evidence = ExternalReconciliationEvidence(**reconciliation_evidence_kwargs(
        provider_reference="provider-operation-1",
    ))

    assert action.terminal_reason == "Recovery supersession"
    assert attempt.retry_authorization_id == "retry-auth-1"
    assert authorization.authorization_evidence_reference == "evidence-1"
    assert evidence.provider_reference == "provider-operation-1"


@pytest.mark.parametrize(
    ("schema_factory", "field_name"),
    [
        (lambda: LogicalAction(**logical_action_kwargs(loop_node_id=" \t")),
         "loop_node_id"),
        (lambda: LogicalAction(**logical_action_kwargs(branch_context="\n")),
         "branch_context"),
        (lambda: LogicalAction(**logical_action_kwargs(terminal_reason="  ")),
         "terminal_reason"),
        (lambda: ActionAttempt(**action_attempt_kwargs(
            retry_authorization_id=" ",
        )),
         "retry_authorization_id"),
        (lambda: RetryAuthorization(**retry_authorization_kwargs(
            authorization_evidence_reference="\t",
        )),
         "authorization_evidence_reference"),
        (lambda: ExternalReconciliationEvidence(
            **reconciliation_evidence_kwargs(provider_reference=" "),
        ),
         "provider_reference"),
    ],
)
def test_whitespace_optional_string_fields_are_rejected(schema_factory, field_name):
    with pytest.raises(ValidationError) as captured:
        schema_factory()

    assert field_name in str(captured.value)


@pytest.mark.parametrize(
    ("schema_factory", "missing_field"),
    [
        (lambda values: LogicalAction(**values),
         "logical_action_id"),
        (lambda values: ActionAttempt(**values),
         "attempt_id"),
        (lambda values: DispatchClaim(**values),
         "dispatch_claim_id"),
        (lambda values: RetryAuthorization(**values),
         "retry_authorization_id"),
        (lambda values: ExternalReconciliationEvidence(**values),
         "evidence_id"),
    ],
)
def test_missing_required_fields_for_each_schema_are_rejected(
    schema_factory,
    missing_field,
):
    factories = {
        "logical_action_id": logical_action_kwargs,
        "attempt_id": action_attempt_kwargs,
        "dispatch_claim_id": dispatch_claim_kwargs,
        "retry_authorization_id": retry_authorization_kwargs,
        "evidence_id": reconciliation_evidence_kwargs,
    }
    values = factories[missing_field]()
    values.pop(missing_field)

    with pytest.raises(ValidationError) as captured:
        schema_factory(values)

    assert missing_field in str(captured.value)


@pytest.mark.parametrize("loop_iteration", [0, -1])
def test_loop_iteration_must_be_positive_when_supplied(loop_iteration):
    with pytest.raises(ValidationError):
        LogicalAction(**logical_action_kwargs(loop_iteration=loop_iteration))
