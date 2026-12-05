from enum import Enum
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


# Execution status transitions
class ExecutionStatus(str, Enum):
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    PAUSED = "PAUSED"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ExecutionTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_status: ExecutionStatus
    target_status: ExecutionStatus


class ExecutionTransitionErrorDetail(BaseModel):
    code: str
    message: str
    field: str = "status"


class ExecutionTransitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ExecutionStatus
    changed: bool


# Workflow execution schemas
ExecutionNodeKind = Literal[
    "start",
    "checkArmy",
    "searchOpponent",
    "checkLoot",
    "condition",
    "attack",
    "returnHome",
    "retrainArmy",
    "end",
]

ExecutionRunStatus = Literal[
    "running",
    "interrupted",
    "completed",
    "failed",
]

StepStatus = Literal[
    "pending",
    "running",
    "completed",
    "interrupted",
    "failed",
    "skipped",
]


class ExecutionNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    kind: ExecutionNodeKind
    label: str = Field(min_length=1)
    config: dict[str, Any] = Field(default_factory=dict)


class ExecutionConnection(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    source_handle: str | None = Field(
        default=None,
        validation_alias=AliasChoices("source_handle", "sourceHandle"),
    )


class ExecutionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workflow_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    nodes: list[ExecutionNode] = Field(min_length=1, max_length=500)
    connections: list[ExecutionConnection] = Field(
        default_factory=list,
        max_length=2000,
    )


class ExecutionValidationNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    label: str = Field(min_length=1)
    config: dict[str, Any] = Field(default_factory=dict)


class ExecutionValidationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workflow_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    nodes: list[ExecutionValidationNode] = Field(min_length=1, max_length=500)
    connections: list[ExecutionConnection] = Field(
        default_factory=list,
        max_length=2000,
    )


class ExecutionCheckpoint(BaseModel):
    step_id: str
    step_label: str
    saved_at: str
    completed_steps: list[str]
    next_step_id: str | None = None


class ExecutionStepResponse(BaseModel):
    step_id: str
    step_index: int
    label: str
    kind: ExecutionNodeKind
    status: StepStatus
    will_execute: bool
    attempts: int
    started_at: str | None = None
    completed_at: str | None = None
    updated_at: str
    last_error: str | None = None


class ExecutionSummaryResponse(BaseModel):
    id: str
    workflow_id: str
    workflow_name: str
    status: ExecutionRunStatus
    current_step_id: str | None = None
    current_step_label: str | None = None
    completed_steps: list[str]
    last_checkpoint: ExecutionCheckpoint | None = None
    started_at: str
    updated_at: str
    completed_at: str | None = None
    interrupted_at: str | None = None
    resumed_at: str | None = None
    last_error: str | None = None
    step_count: int
    completed_count: int
    progress: int


class ExecutionResponse(ExecutionSummaryResponse):
    steps: list[ExecutionStepResponse]