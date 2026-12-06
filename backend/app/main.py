import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.execution_routes import router as execution_router
from app.api.node_routes import router as node_router
from app.api.workflow_routes import router as workflow_router
from app.services.execution_manager import ExecutionManager, StepRunner
from app.services.execution_store import RecoveryStore

logger = logging.getLogger(__name__)


def create_app(
    database_path: str | Path | None = None,
    simulated_step_delay_seconds: float = 0.7,
    step_runner: StepRunner | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configured_path = database_path or os.environ.get("RAIDFLOW_RECOVERY_DB")
        resolved_path = Path(configured_path) if configured_path else Path(__file__).resolve().parents[1] / "db.sqlite3"
        store = RecoveryStore(resolved_path)
        interrupted_count = store.mark_running_executions_interrupted()
        if interrupted_count:
            logger.warning("Marked %s execution(s) interrupted after server startup.", interrupted_count)
        manager = ExecutionManager(store, simulated_step_delay_seconds, step_runner)
        application.state.execution_manager = manager
        try:
            yield
        finally:
            await manager.close()

    application = FastAPI(
        title="Clash Visual Raid Automation API",
        version="0.1.0",
        description="Backend services for building and validating visual raid workflows.",
        lifespan=lifespan,
    )

    application.include_router(node_router)
    application.include_router(workflow_router)
    application.include_router(execution_router)

    @application.exception_handler(RequestValidationError)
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

    @application.get("/health")
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
