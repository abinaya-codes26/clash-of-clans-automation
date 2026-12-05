from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.execution import ExecutionStatus


class CheckpointStatus(str, Enum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class RecoveryPosition(str, Enum):
    RESUME_CURRENT = "RESUME_CURRENT"
    RESTART_NODE = "RESTART_NODE"
    RETURN_TO_LOOP_NODE = "RETURN_TO_LOOP_NODE"
    EXIT_LOOP = "EXIT_LOOP"
    SELECT_BRANCH = "SELECT_BRANCH"
    WAIT_FOR_CONFIRMATION = "WAIT_FOR_CONFIRMATION"
    STOP = "STOP"


class CheckpointTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_status: CheckpointStatus
    target_status: CheckpointStatus


class CheckpointTransitionErrorDetail(BaseModel):
    code: str
    message: str
    field: str = "status"


class CheckpointTransitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: CheckpointStatus
    changed: bool


class CheckpointEventDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_id: str = Field(min_length=1)
    checkpoint_id: str = Field(min_length=1)
    step_sequence: int = Field(ge=1)
    previous_event_id: str | None = None
    previous_status_event_id: str | None = None
    node_id: str = Field(min_length=1)
    loop_node_id: str | None = None
    loop_iteration: int | None = Field(default=None, ge=1)
    branch_source_port: str | None = None
    branch_target_port: str | None = None
    branch_context: str | None = None
    status: CheckpointStatus
    next_node_id: str | None = None
    recovery_reason: str | None = None
    recovery_position: RecoveryPosition | None = None
    recovery_target_node_id: str | None = None
    recovery_loop_iteration: int | None = Field(default=None, ge=1)
    recovery_branch_context: str | None = None
    recovery_from_checkpoint_id: str | None = None
    recovery_decision_required: bool = False


class CheckpointEvent(CheckpointEventDraft):
    event_sequence: int = Field(ge=1)
    committed_at: datetime


class ExecutionProgressPointer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_id: str = Field(min_length=1)
    current_checkpoint_id: str | None = None
    current_step_sequence: int = Field(default=0, ge=0)
    next_node_id: str | None = None
    last_committed_checkpoint_id: str | None = None
    execution_status: ExecutionStatus
    expected_version: int = Field(default=0, ge=0)


class CheckpointHistorySnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_id: str = Field(min_length=1)
    progress: ExecutionProgressPointer
    events: list[CheckpointEvent] = Field(default_factory=list)


class CheckpointAppendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event: CheckpointEventDraft
    target_execution_status: ExecutionStatus
    expected_version: int = Field(ge=0)


class CheckpointAppendResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: bool
    event: CheckpointEvent | None = None
    progress: ExecutionProgressPointer | None = None
