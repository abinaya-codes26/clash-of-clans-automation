from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.node_routes import router as node_router
from app.api.workflow_routes import router as workflow_router

app = FastAPI(
    title="Clash Visual Raid Automation API",
    version="0.1.0",
    description="Backend services for building and validating visual raid workflows.",
)

app.include_router(node_router)
app.include_router(workflow_router)


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request: Request, exc: RequestValidationError):
    errors = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"] if part != "body")
        is_safety_error = location == "safety" or location.startswith("safety.")
        errors.append({
            "code": "INVALID_SAFETY_CONFIG" if is_safety_error else "INVALID_REQUEST",
            "message": error["msg"],
            "field": location or None,
        })
    return JSONResponse(status_code=422, content={"valid": False, "errors": errors})


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
