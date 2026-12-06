from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)
from app.schemas.execution import ExecutionStatus


def reject_whitespace_only_string(field_name: str, value: object) -> object:
    if isinstance(value, str) and not value.strip():
        raise ValueError(f"{field_name} must not contain only whitespace")
    return value


class LogicalActionStatus(str, Enum):
    PENDING = "PENDING"
    READY = "READY"
    DISPATCH_PENDING = "DISPATCH_PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    CONFIRMED_APPLIED = "CONFIRMED_APPLIED"
    CONFIRMED_NOT_APPLIED = "CONFIRMED_NOT_APPLIED"
    UNKNOWN = "UNKNOWN"
    EXHAUSTED = "EXHAUSTED"
    SUPERSEDED = "SUPERSEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ActionAttemptStatus(str, Enum):
    CREATED = "CREATED"
    CLAIMED = "CLAIMED"
    DISPATCHED = "DISPATCHED"
    UNKNOWN = "UNKNOWN"
    CONFIRMED_APPLIED = "CONFIRMED_APPLIED"
    CONFIRMED_NOT_APPLIED = "CONFIRMED_NOT_APPLIED"
    SUPERSEDED = "SUPERSEDED"


class DispatchClaimStatus(str, Enum):
    CLAIMED = "CLAIMED"
    DISPATCHED = "DISPATCHED"
    RESOLVED = "RESOLVED"
    ISOLATED = "ISOLATED"
    STALE = "STALE"


class ExternalActionOutcome(str, Enum):
    CONFIRMED_APPLIED = "CONFIRMED_APPLIED"
    CONFIRMED_NOT_APPLIED = "CONFIRMED_NOT_APPLIED"
    UNKNOWN = "UNKNOWN"


class LogicalAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    logical_action_id: str = Field(min_length=1)
    execution_id: str = Field(min_length=1)
    step_sequence: int = Field(ge=1)
    node_id: str = Field(min_length=1)
    loop_node_id: str | None = None
    loop_iteration: int | None = Field(default=None, ge=1)
    branch_source_port: str | None = None
    branch_target_port: str | None = None
    branch_context: str | None = None
    action_slot_ordinal: int = Field(ge=1)
    action_slot_key: str = Field(min_length=1)
    action_type: str = Field(min_length=1)
    payload_fingerprint: str = Field(min_length=1)
    status: LogicalActionStatus
    created_at: datetime
    updated_at: datetime
    terminal_at: datetime | None = None
    terminal_reason: str | None = None

    @field_validator("*", mode="before")
    @classmethod
    def validate_string_fields(cls, value: object, info: ValidationInfo) -> object:
        return reject_whitespace_only_string(info.field_name or "field", value)


class ActionAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt_id: str = Field(min_length=1)
    logical_action_id: str = Field(min_length=1)
    execution_id: str = Field(min_length=1)
    attempt_sequence: int = Field(ge=1)
    idempotency_key: str = Field(min_length=1)
    payload_fingerprint: str = Field(min_length=1)
    status: ActionAttemptStatus
    retry_authorization_id: str | None = None
    external_outcome: ExternalActionOutcome | None = None
    created_at: datetime
    dispatched_at: datetime | None = None
    outcome_resolved_at: datetime | None = None

    @field_validator("*", mode="before")
    @classmethod
    def validate_string_fields(cls, value: object, info: ValidationInfo) -> object:
        return reject_whitespace_only_string(info.field_name or "field", value)

    @model_validator(mode="after")
    def validate_retry_authorization_linkage(self) -> "ActionAttempt":
        if self.attempt_sequence > 1 and self.retry_authorization_id is None:
            raise ValueError(
                "retry_authorization_id is required for attempt_sequence greater than 1"
            )
        return self


class DispatchClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dispatch_claim_id: str = Field(min_length=1)
    execution_id: str = Field(min_length=1)
    logical_action_id: str = Field(min_length=1)
    attempt_id: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)
    status: DispatchClaimStatus
    owner_id: str = Field(min_length=1)
    fencing_token: int = Field(ge=1)
    claimed_at: datetime
    lease_expires_at: datetime
    resolved_at: datetime | None = None
    isolated_at: datetime | None = None

    @field_validator("*", mode="before")
    @classmethod
    def validate_string_fields(cls, value: object, info: ValidationInfo) -> object:
        return reject_whitespace_only_string(info.field_name or "field", value)


class RetryAuthorization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retry_authorization_id: str = Field(min_length=1)
    execution_id: str = Field(min_length=1)
    logical_action_id: str = Field(min_length=1)
    previous_attempt_id: str = Field(min_length=1)
    authorization_reason: str = Field(min_length=1)
    authorization_evidence_reference: str | None = None
    authorized_at: datetime
    expires_at: datetime | None = None

    @field_validator("*", mode="before")
    @classmethod
    def validate_string_fields(cls, value: object, info: ValidationInfo) -> object:
        return reject_whitespace_only_string(info.field_name or "field", value)


class ExternalReconciliationEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(min_length=1)
    execution_id: str = Field(min_length=1)
    logical_action_id: str = Field(min_length=1)
    attempt_id: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)
    payload_fingerprint: str = Field(min_length=1)
    evidence_source: str = Field(min_length=1)
    provider_reference: str | None = None
    observed_at: datetime
    evidence_details: dict[str, Any] = Field(default_factory=dict)

    @field_validator("*", mode="before")
    @classmethod
    def validate_string_fields(cls, value: object, info: ValidationInfo) -> object:
        return reject_whitespace_only_string(info.field_name or "field", value)


class LogicalActionTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_status: LogicalActionStatus
    target_status: LogicalActionStatus
    reconciliation_performed: bool = False


class LogicalActionTransitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: LogicalActionStatus
    changed: bool


class ActionAttemptTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_status: ActionAttemptStatus
    target_status: ActionAttemptStatus
    reconciliation_performed: bool = False
    safe_to_supersede: bool = False
    existing_external_outcome: ExternalActionOutcome | None = None
    target_external_outcome: ExternalActionOutcome | None = None


class ActionAttemptTransitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ActionAttemptStatus
    changed: bool


class DispatchClaimTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_status: DispatchClaimStatus
    target_status: DispatchClaimStatus
    resolution_evidence: ExternalActionOutcome | None = None
    guaranteed_no_effect: bool = False
    validated_never_dispatched: bool = False


class DispatchClaimTransitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: DispatchClaimStatus
    changed: bool


class ActionAttemptIdempotencyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key_lookup_performed: bool
    requested_attempt: ActionAttempt
    existing_attempt: ActionAttempt | None = None


class ActionAttemptIdempotencyResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    duplicate: bool
    dispatch_allowed: bool
    attempt: ActionAttempt


class ActionRetryIdempotencyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    previous_attempt: ActionAttempt
    previous_claim: DispatchClaim | None = None
    execution_claim_snapshot: list[DispatchClaim]
    new_attempt: ActionAttempt
    retry_authorization: RetryAuthorization | None = None


class SafeRetryValidationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    logical_action: LogicalAction
    previous_attempt: ActionAttempt
    previous_claim: DispatchClaim | None = None
    new_attempt: ActionAttempt
    retry_authorization: RetryAuthorization | None = None
    execution_claim_snapshot: list[DispatchClaim]
    attempt_history: list[ActionAttempt]
    maximum_attempts: int = Field(ge=1)
    execution_status: ExecutionStatus
    checkpoint_safe_for_retry: bool
    lease_fencing_valid: bool
    key_lookup_performed: bool
    existing_attempt: ActionAttempt | None = None
    validation_time: datetime | None = None


class SafeRetryValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accepted: bool
    reason: str = Field(min_length=1)
    retry_attempt: ActionAttempt | None = None
    duplicate: bool = False


class ActionOutcomeCheckpointRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome_persisted: bool
    checkpoint_committed: bool = False
    execution_advanced: bool = False


class ActionOutcomeCheckpointResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checkpoint_allowed: bool
    execution_advance_allowed: bool
