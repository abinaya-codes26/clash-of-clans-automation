from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class WorkflowNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    type: str = Field(min_length=1)
    label: str | None = None
    position: dict[str, float] | None = None
    config: dict[str, Any] = Field(default_factory=dict)


class WorkflowSafetySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minimum_trophy_floor: int = Field(default=0, ge=0, le=10000, strict=True)
    maximum_retry_attempts: int = Field(default=3, ge=0, le=10, strict=True)
    disable_gem_spending: bool = Field(default=True, strict=True)
    require_army_readiness: bool = Field(default=True, strict=True)


class WorkflowConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    source_port: str | None = None
    target_port: str | None = None


class WorkflowGraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="Untitled workflow", min_length=1)
    nodes: list[WorkflowNode] = Field(default_factory=list)
    connections: list[WorkflowConnection] = Field(default_factory=list)
    safety: WorkflowSafetySettings = Field(default_factory=WorkflowSafetySettings)


class ValidationErrorDetail(BaseModel):
    code: str
    message: str
    field: str | None = None


class WorkflowValidationResponse(BaseModel):
    valid: bool
    errors: list[ValidationErrorDetail] = Field(default_factory=list)
