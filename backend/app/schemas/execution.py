from enum import Enum

from pydantic import BaseModel, ConfigDict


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
