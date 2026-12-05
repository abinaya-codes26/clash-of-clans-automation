import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.schemas.execution import ExecutionNode


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class RecoveryStore:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS executions (
                    id TEXT PRIMARY KEY,
                    workflow_id TEXT NOT NULL,
                    workflow_name TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('running', 'interrupted', 'completed', 'failed')),
                    workflow_json TEXT NOT NULL,
                    execution_order_json TEXT NOT NULL,
                    current_step_id TEXT,
                    current_step_label TEXT,
                    completed_steps_json TEXT NOT NULL DEFAULT '[]',
                    last_checkpoint_json TEXT,
                    started_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT,
                    interrupted_at TEXT,
                    resumed_at TEXT,
                    last_error TEXT,
                    idempotency_key TEXT UNIQUE
                );

                CREATE INDEX IF NOT EXISTS executions_workflow_updated
                    ON executions (workflow_id, updated_at DESC);
                CREATE INDEX IF NOT EXISTS executions_updated
                    ON executions (updated_at DESC);

                CREATE TABLE IF NOT EXISTS execution_steps (
                    execution_id TEXT NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
                    step_id TEXT NOT NULL,
                    step_index INTEGER NOT NULL,
                    label TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('pending', 'running', 'completed', 'interrupted', 'failed', 'skipped')),
                    will_execute INTEGER NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    started_at TEXT,
                    completed_at TEXT,
                    updated_at TEXT NOT NULL,
                    last_error TEXT,
                    PRIMARY KEY (execution_id, step_id)
                );

                CREATE INDEX IF NOT EXISTS execution_steps_order
                    ON execution_steps (execution_id, step_index);
                """
            )

    def create_execution(
        self,
        workflow_id: str,
        workflow_name: str,
        workflow: dict[str, Any],
        nodes: list[ExecutionNode],
        execution_order: list[str],
        idempotency_key: str | None,
    ) -> tuple[dict[str, Any], bool]:
        execution_id = str(uuid4())
        now = _utc_now()
        workflow_json = json.dumps(workflow, separators=(",", ":"))
        execution_order_json = json.dumps(execution_order, separators=(",", ":"))
        executable_ids = set(execution_order)

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if idempotency_key:
                existing = connection.execute(
                    "SELECT id FROM executions WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if existing:
                    return self._get_execution(connection, existing["id"]), False

            connection.execute(
                """
                INSERT INTO executions (
                    id, workflow_id, workflow_name, status, workflow_json,
                    execution_order_json, completed_steps_json, started_at, updated_at,
                    idempotency_key
                ) VALUES (?, ?, ?, 'running', ?, ?, '[]', ?, ?, ?)
                """,
                (
                    execution_id,
                    workflow_id,
                    workflow_name,
                    workflow_json,
                    execution_order_json,
                    now,
                    now,
                    idempotency_key,
                ),
            )
            connection.executemany(
                """
                INSERT INTO execution_steps (
                    execution_id, step_id, step_index, label, kind, status,
                    will_execute, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        execution_id,
                        node.id,
                        index,
                        node.label,
                        node.kind,
                        "pending" if node.id in executable_ids else "skipped",
                        int(node.id in executable_ids),
                        now,
                    )
                    for index, node in enumerate(nodes)
                ],
            )
            return self._get_execution(connection, execution_id), True

    def mark_running_executions_interrupted(self) -> int:
        now = _utc_now()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            active_ids = [
                row["id"]
                for row in connection.execute(
                    "SELECT id FROM executions WHERE status = 'running'"
                ).fetchall()
            ]
            if not active_ids:
                return 0
            connection.executemany(
                """
                UPDATE execution_steps
                SET status = 'interrupted', updated_at = ?
                WHERE execution_id = ? AND status = 'running'
                """,
                [(now, execution_id) for execution_id in active_ids],
            )
            connection.executemany(
                """
                UPDATE executions
                SET status = 'interrupted', interrupted_at = ?, updated_at = ?
                WHERE id = ? AND status = 'running'
                """,
                [(now, now, execution_id) for execution_id in active_ids],
            )
            return len(active_ids)

    def mark_step_running(self, execution_id: str, step_id: str) -> None:
        now = _utc_now()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            execution = connection.execute(
                "SELECT status FROM executions WHERE id = ?",
                (execution_id,),
            ).fetchone()
            step = connection.execute(
                "SELECT status, will_execute FROM execution_steps WHERE execution_id = ? AND step_id = ?",
                (execution_id, step_id),
            ).fetchone()
            if not execution or execution["status"] != "running":
                raise ValueError(f"Execution '{execution_id}' is not running.")
            if not step or not step["will_execute"] or step["status"] == "completed":
                raise ValueError(f"Step '{step_id}' is not available to run.")

            connection.execute(
                """
                UPDATE execution_steps
                SET status = 'running', attempts = attempts + 1,
                    started_at = ?, completed_at = NULL, updated_at = ?, last_error = NULL
                WHERE execution_id = ? AND step_id = ?
                """,
                (now, now, execution_id, step_id),
            )
            step_label = connection.execute(
                "SELECT label FROM execution_steps WHERE execution_id = ? AND step_id = ?",
                (execution_id, step_id),
            ).fetchone()["label"]
            connection.execute(
                """
                UPDATE executions
                SET current_step_id = ?, current_step_label = ?, updated_at = ?, last_error = NULL
                WHERE id = ?
                """,
                (step_id, step_label, now, execution_id),
            )

    def complete_step(self, execution_id: str, step_id: str) -> None:
        now = _utc_now()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            step = connection.execute(
                """
                SELECT label, status FROM execution_steps
                WHERE execution_id = ? AND step_id = ?
                """,
                (execution_id, step_id),
            ).fetchone()
            if not step or step["status"] != "running":
                raise ValueError(f"Step '{step_id}' is not running.")

            connection.execute(
                """
                UPDATE execution_steps
                SET status = 'completed', completed_at = ?, updated_at = ?, last_error = NULL
                WHERE execution_id = ? AND step_id = ?
                """,
                (now, now, execution_id, step_id),
            )
            completed_steps = [
                row["step_id"]
                for row in connection.execute(
                    """
                    SELECT step_id FROM execution_steps
                    WHERE execution_id = ? AND will_execute = 1 AND status = 'completed'
                    ORDER BY step_index
                    """,
                    (execution_id,),
                ).fetchall()
            ]
            next_step = connection.execute(
                """
                SELECT step_id FROM execution_steps
                WHERE execution_id = ? AND will_execute = 1 AND status != 'completed'
                ORDER BY step_index LIMIT 1
                """,
                (execution_id,),
            ).fetchone()
            checkpoint = {
                "step_id": step_id,
                "step_label": step["label"],
                "saved_at": now,
                "completed_steps": completed_steps,
                "next_step_id": next_step["step_id"] if next_step else None,
            }
            status = "running" if next_step else "completed"
            connection.execute(
                """
                UPDATE executions
                SET status = ?, current_step_id = ?, current_step_label = ?,
                    completed_steps_json = ?, last_checkpoint_json = ?,
                    updated_at = ?, completed_at = ?, last_error = NULL
                WHERE id = ?
                """,
                (
                    status,
                    step_id,
                    step["label"],
                    json.dumps(completed_steps),
                    json.dumps(checkpoint),
                    now,
                    None if next_step else now,
                    execution_id,
                ),
            )

    def fail_step(self, execution_id: str, step_id: str, message: str) -> None:
        now = _utc_now()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                UPDATE execution_steps
                SET status = 'failed', updated_at = ?, last_error = ?
                WHERE execution_id = ? AND step_id = ? AND status = 'running'
                """,
                (now, message, execution_id, step_id),
            )
            connection.execute(
                """
                UPDATE executions
                SET status = 'failed', current_step_id = ?, updated_at = ?, last_error = ?
                WHERE id = ? AND status = 'running'
                """,
                (step_id, now, message, execution_id),
            )

    def prepare_resume(self, execution_id: str) -> dict[str, Any] | None:
        now = _utc_now()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            execution = connection.execute(
                "SELECT status FROM executions WHERE id = ?",
                (execution_id,),
            ).fetchone()
            if not execution:
                return None
            if execution["status"] not in {"interrupted", "failed"}:
                raise ValueError("Only interrupted or failed executions can be resumed.")

            connection.execute(
                """
                UPDATE execution_steps
                SET status = 'pending', updated_at = ?, last_error = NULL
                WHERE execution_id = ? AND will_execute = 1
                    AND status IN ('interrupted', 'failed', 'running')
                """,
                (now, execution_id),
            )
            next_step = connection.execute(
                """
                SELECT step_id, label FROM execution_steps
                WHERE execution_id = ? AND will_execute = 1 AND status != 'completed'
                ORDER BY step_index LIMIT 1
                """,
                (execution_id,),
            ).fetchone()
            if not next_step:
                raise ValueError("This execution has no remaining steps to resume.")
            connection.execute(
                """
                UPDATE executions
                SET status = 'running', current_step_id = ?, current_step_label = ?,
                    updated_at = ?, resumed_at = ?, last_error = NULL
                WHERE id = ?
                """,
                (next_step["step_id"], next_step["label"], now, now, execution_id),
            )
            return self._get_execution(connection, execution_id)

    def get_execution(self, execution_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            return self._get_execution(connection, execution_id)

    def list_executions(self, workflow_id: str | None, limit: int) -> list[dict[str, Any]]:
        with self._connect() as connection:
            if workflow_id:
                rows = connection.execute(
                    """
                    SELECT id FROM executions WHERE workflow_id = ?
                    ORDER BY updated_at DESC LIMIT ?
                    """,
                    (workflow_id, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT id FROM executions ORDER BY updated_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [self._get_summary(connection, row["id"]) for row in rows]

    def _get_execution(
        self,
        connection: sqlite3.Connection,
        execution_id: str,
    ) -> dict[str, Any] | None:
        summary = self._get_summary(connection, execution_id)
        if not summary:
            return None
        rows = connection.execute(
            """
            SELECT step_id, step_index, label, kind, status, will_execute,
                attempts, started_at, completed_at, updated_at, last_error
            FROM execution_steps WHERE execution_id = ? ORDER BY step_index
            """,
            (execution_id,),
        ).fetchall()
        return {
            **summary,
            "steps": [
                {
                    **dict(row),
                    "will_execute": bool(row["will_execute"]),
                }
                for row in rows
            ],
        }

    def _get_summary(
        self,
        connection: sqlite3.Connection,
        execution_id: str,
    ) -> dict[str, Any] | None:
        row = connection.execute(
            "SELECT * FROM executions WHERE id = ?",
            (execution_id,),
        ).fetchone()
        if not row:
            return None
        counts = connection.execute(
            """
            SELECT COUNT(*) AS step_count,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_count,
                SUM(CASE WHEN will_execute = 1 THEN 1 ELSE 0 END) AS executable_count
            FROM execution_steps WHERE execution_id = ?
            """,
            (execution_id,),
        ).fetchone()
        completed_count = counts["completed_count"] or 0
        executable_count = counts["executable_count"] or 0
        return {
            "id": row["id"],
            "workflow_id": row["workflow_id"],
            "workflow_name": row["workflow_name"],
            "status": row["status"],
            "current_step_id": row["current_step_id"],
            "current_step_label": row["current_step_label"],
            "completed_steps": json.loads(row["completed_steps_json"]),
            "last_checkpoint": json.loads(row["last_checkpoint_json"]) if row["last_checkpoint_json"] else None,
            "started_at": row["started_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
            "interrupted_at": row["interrupted_at"],
            "resumed_at": row["resumed_at"],
            "last_error": row["last_error"],
            "step_count": counts["step_count"],
            "completed_count": completed_count,
            "progress": round(completed_count / executable_count * 100) if executable_count else 0,
        }
