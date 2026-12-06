from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response

from app.schemas.execution import (
    ExecutionCreateRequest,
    ExecutionResponse,
    ExecutionSummaryResponse,
    ExecutionValidationRequest,
)
from app.schemas.workflow import WorkflowValidationResponse
from app.services.execution_manager import ExecutionManager
from app.services.execution_validation import validate_execution_workflow

router = APIRouter(prefix="/api/executions", tags=["executions"])


def _manager_for(request: Request) -> ExecutionManager:
    manager = getattr(request.app.state, "execution_manager", None)
    if not manager:
        raise HTTPException(status_code=503, detail="Execution storage is not ready.")
    return manager


@router.post("/validate", response_model=WorkflowValidationResponse)
def validate_execution_workflow_json(
    workflow: ExecutionValidationRequest,
) -> WorkflowValidationResponse:
    errors = validate_execution_workflow(workflow)
    return WorkflowValidationResponse(valid=len(errors) == 0, errors=errors)


@router.post("", response_model=ExecutionResponse, status_code=202)
async def start_execution(
    workflow: ExecutionCreateRequest,
    response: Response,
    request: Request,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> dict:
    if idempotency_key and len(idempotency_key) > 128:
        raise HTTPException(status_code=422, detail="Idempotency-Key must be at most 128 characters.")
    try:
        execution, created = await _manager_for(request).start_execution(workflow, idempotency_key)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    response.status_code = 202 if created else 200
    return execution


@router.get("", response_model=list[ExecutionSummaryResponse])
def list_executions(
    request: Request,
    workflow_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[dict]:
    return _manager_for(request).list_executions(workflow_id, limit)


@router.get("/{execution_id}", response_model=ExecutionResponse)
def get_execution(execution_id: str, request: Request) -> dict:
    execution = _manager_for(request).get_execution(execution_id)
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found.")
    return execution


@router.post("/{execution_id}/resume", response_model=ExecutionResponse, status_code=202)
async def resume_execution(execution_id: str, request: Request) -> dict:
    try:
        execution = _manager_for(request).resume_execution(execution_id)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found.")
    return execution
