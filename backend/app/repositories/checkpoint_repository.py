from enum import Enum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.checkpoint import (
    CheckpointAppendRequest,
    CheckpointAppendResult,
    CheckpointEvent,
    ExecutionProgressPointer,
)


class CheckpointRepositoryStatus(str, Enum):
    SUCCESS = "SUCCESS"
    CONFLICT = "CONFLICT"
    NOT_FOUND = "NOT_FOUND"
    STALE = "STALE"
    POINTER_MISMATCH = "POINTER_MISMATCH"


class CheckpointRepositoryResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: CheckpointRepositoryStatus
    event: CheckpointEvent | None = None
    progress: ExecutionProgressPointer | None = None
    message: str = Field(default="")


class CheckpointRepository(Protocol):
    def get_execution_progress(
        self,
        execution_id: str,
    ) -> ExecutionProgressPointer | None:
        """Return the latest execution progress pointer."""

    def get_latest_checkpoint_event(
        self,
        execution_id: str,
    ) -> CheckpointEvent | None:
        """Return the latest committed checkpoint event."""

    def get_latest_event_for_workflow_position(
        self,
        execution_id: str,
        step_sequence: int,
        node_id: str,
        loop_node_id: str | None,
        loop_iteration: int | None,
        branch_source_port: str | None,
        branch_target_port: str | None,
        branch_context: str | None,
    ) -> CheckpointEvent | None:
        """Return the latest event for one workflow position."""

    def get_latest_loop_event(
        self,
        execution_id: str,
        loop_node_id: str,
    ) -> CheckpointEvent | None:
        """Return the latest workflow position for a Loop node."""

    def get_checkpoint_history(
        self,
        execution_id: str,
    ) -> list[CheckpointEvent]:
        """Return committed checkpoint events ordered by event_sequence."""

    def append_checkpoint_event_atomic(
        self,
        request: CheckpointAppendRequest,
    ) -> CheckpointRepositoryResult:
        """Atomically allocate event sequence, append history, and update progress."""
