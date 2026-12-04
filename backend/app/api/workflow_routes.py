from fastapi import APIRouter

from app.schemas.workflow import WorkflowGraph, WorkflowValidationResponse
from app.services.workflow_validation import validate_workflow

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


@router.post("/validate", response_model=WorkflowValidationResponse)
def validate_workflow_json(workflow: WorkflowGraph) -> WorkflowValidationResponse:
    errors = validate_workflow(workflow)
    return WorkflowValidationResponse(valid=len(errors) == 0, errors=errors)
