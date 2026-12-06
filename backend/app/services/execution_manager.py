import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from app.schemas.execution import ExecutionCreateRequest, ExecutionNode
from app.services.execution_store import RecoveryStore

logger = logging.getLogger(__name__)
StepRunner = Callable[[dict[str, Any]], Awaitable[None]]


def build_execution_order(request: ExecutionCreateRequest) -> list[str]:
    nodes_by_id: dict[str, ExecutionNode] = {}
    for node in request.nodes:
        if node.id in nodes_by_id:
            raise ValueError(f"Workflow contains duplicate node id '{node.id}'.")
        nodes_by_id[node.id] = node

    starts = [node.id for node in request.nodes if node.kind == "start"]
    if len(starts) != 1:
        raise ValueError("A workflow must contain exactly one Start node.")

    outgoing: dict[str, list[Any]] = {}
    connection_ids: set[str] = set()
    for connection in request.connections:
        if connection.id in connection_ids:
            raise ValueError(f"Workflow contains duplicate connection id '{connection.id}'.")
        connection_ids.add(connection.id)
        if connection.source not in nodes_by_id or connection.target not in nodes_by_id:
            raise ValueError(f"Connection '{connection.id}' references an unknown node.")
        if connection.source == connection.target:
            raise ValueError(f"Connection '{connection.id}' cannot connect a node to itself.")
        outgoing.setdefault(connection.source, []).append(connection)

    order: list[str] = []
    pending = [starts[0]]
    visited: set[str] = set()
    while pending:
        node_id = pending.pop(0)
        if node_id in visited:
            continue
        visited.add(node_id)
        order.append(node_id)
        node = nodes_by_id[node_id]
        connections = outgoing.get(node_id, [])
        if node.kind == "condition":
            branch = str(node.config.get("simulatedOutcome", "yes")).lower()
            if branch not in {"yes", "no"}:
                raise ValueError(f"Condition node '{node_id}' must select a YES or NO branch.")
            connections = [
                connection
                for connection in connections
                if (connection.source_handle or "").lower() == branch
            ]
        pending.extend(connection.target for connection in connections if connection.target not in visited)

    return order


async def _simulated_step_runner(_step: dict[str, Any], delay_seconds: float) -> None:
    await asyncio.sleep(delay_seconds)


class ExecutionManager:
    def __init__(
        self,
        store: RecoveryStore,
        step_delay_seconds: float = 0.7,
        step_runner: StepRunner | None = None,
    ):
        self.store = store
        self.step_delay_seconds = max(0.0, step_delay_seconds)
        self.step_runner = step_runner or self._run_simulated_step
        self._tasks: dict[str, asyncio.Task[None]] = {}

    async def start_execution(
        self,
        request: ExecutionCreateRequest,
        idempotency_key: str | None,
    ) -> tuple[dict[str, Any], bool]:
        execution_order = build_execution_order(request)
        workflow = request.model_dump(mode="json")
        execution, created = self.store.create_execution(
            workflow_id=request.workflow_id,
            workflow_name=request.name,
            workflow=workflow,
            nodes=request.nodes,
            execution_order=execution_order,
            idempotency_key=idempotency_key,
        )
        if created:
            self._schedule(execution["id"])
        return execution, created

    def resume_execution(self, execution_id: str) -> dict[str, Any] | None:
        execution = self.store.prepare_resume(execution_id)
        if execution:
            self._schedule(execution_id)
        return execution

    def list_executions(self, workflow_id: str | None, limit: int) -> list[dict[str, Any]]:
        return self.store.list_executions(workflow_id, limit)

    def get_execution(self, execution_id: str) -> dict[str, Any] | None:
        return self.store.get_execution(execution_id)

    async def close(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()

    async def _run_simulated_step(self, _step: dict[str, Any]) -> None:
        await _simulated_step_runner(_step, self.step_delay_seconds)

    def _schedule(self, execution_id: str) -> None:
        current = self._tasks.get(execution_id)
        if current and not current.done():
            return
        task = asyncio.create_task(self._run(execution_id), name=f"execution-{execution_id}")
        self._tasks[execution_id] = task
        task.add_done_callback(lambda completed: self._task_finished(execution_id, completed))

    def _task_finished(self, execution_id: str, task: asyncio.Task[None]) -> None:
        self._tasks.pop(execution_id, None)
        if task.cancelled():
            return
        error = task.exception()
        if error:
            logger.error(
                "Execution task %s stopped unexpectedly",
                execution_id,
                exc_info=(type(error), error, error.__traceback__),
            )

    async def _run(self, execution_id: str) -> None:
        execution = self.store.get_execution(execution_id)
        if not execution:
            logger.error("Execution %s disappeared before it could run", execution_id)
            return

        for step in execution["steps"]:
            if not step["will_execute"] or step["status"] == "completed":
                continue
            self.store.mark_step_running(execution_id, step["step_id"])
            try:
                await self.step_runner(step)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                message = str(error) or type(error).__name__
                logger.exception("Execution %s failed at step %s", execution_id, step["step_id"])
                self.store.fail_step(execution_id, step["step_id"], message)
                return
            self.store.complete_step(execution_id, step["step_id"])
