# Visual Workflow Builder Backend

This directory contains the Python and FastAPI backend for the Visual Workflow Builder and State Memory & Recovery.

The backend validates workflow JSON and runs the builder's side-effect-free simulation with durable SQLite checkpoints. It does not control Clash of Clans.

## Technology

- Python
- FastAPI
- Pydantic
- SQLite (Python standard library)
- Uvicorn
- HTTPX and pytest for tests

## Project Structure

```text
backend/
├── app/
│   ├── api/
│   │   ├── node_routes.py
│   │   ├── execution_routes.py
│   │   └── workflow_routes.py
│   ├── schemas/
│   │   ├── nodes.py
│   │   ├── execution.py
│   │   └── workflow.py
│   ├── services/
│   │   ├── node_catalog.py
│   │   ├── execution_manager.py
│   │   ├── execution_store.py
│   │   └── workflow_validation.py
│   └── main.py
├── tests/
│   ├── test_api.py
│   ├── test_execution_recovery.py
│   └── test_validation.py
├── requirements.txt
└── README.md
```

## Windows Setup

Open PowerShell in the repository root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks virtual environment activation, allow scripts only for the current PowerShell session:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Start the Server

From the `backend` directory:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Local API base URL:

```text
http://127.0.0.1:8000
```

Swagger documentation:

```text
http://127.0.0.1:8000/docs
```

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Returns the backend health status. |
| GET | `/api/nodes` | Returns the workflow node catalog, node ports, categories, and configuration metadata. |
| POST | `/api/workflows/validate` | Validates workflow JSON and returns the result plus structured errors. |
| POST | `/api/executions/validate` | Validates the frontend builder request format and returns structured errors without creating an execution. |
| POST | `/api/executions` | Starts a simulated workflow and persists its execution and step records. Accepts an optional `Idempotency-Key` header. |
| GET | `/api/executions` | Lists recent executions; accepts optional `workflow_id` and `limit` query parameters. |
| GET | `/api/executions/{execution_id}` | Returns durable execution state, step statuses, and the latest checkpoint. |
| POST | `/api/executions/{execution_id}/resume` | Resumes an interrupted or failed execution from its first incomplete step. |

`POST /api/executions/validate` accepts the same `workflow_id`, `name`, `nodes`, and `connections` shape as the frontend execution request. Nodes use frontend `kind` and `config` values; connections use `source_handle`. It returns `{"valid": true, "errors": []}` for valid requests or structured validation errors otherwise. This endpoint validates only and does not create, persist, schedule, or run an execution.

Execution records are stored in `backend/db.sqlite3` by default. Set `RAIDFLOW_RECOVERY_DB` to use another persistent SQLite path. On startup, executions left in `running` state are marked `interrupted`; completed step records and the last checkpoint remain unchanged.

The Vite development server proxies `/api` to `http://127.0.0.1:8000`. Start the backend and frontend servers in separate terminals.

Resume is safe for the current simulated nodes: they have no game or external side effects. If external actions are added later, their executor must verify external state or use an idempotency/reconciliation strategy before retrying an interrupted action.

## Example Workflow Validation Request

```http
POST http://127.0.0.1:8000/api/workflows/validate
Content-Type: application/json
```

```json
{
  "name": "Simple workflow",
  "nodes": [
    {
      "id": "start-1",
      "type": "manual_start",
      "config": {}
    },
    {
      "id": "army-1",
      "type": "army_ready",
      "config": {
        "minimum_troops": 4,
        "minimum_hero_health": 80
      }
    },
    {
      "id": "deploy-1",
      "type": "deploy_army",
      "config": {
        "strategy": "loot",
        "deployment_delay_seconds": 2
      }
    },
    {
      "id": "delay-1",
      "type": "delay",
      "config": {
        "duration_seconds": 5
      }
    }
  ],
  "connections": [
    {
      "id": "link-1",
      "source": "start-1",
      "target": "army-1",
      "source_port": "out",
      "target_port": "in"
    },
    {
      "id": "link-2",
      "source": "army-1",
      "target": "deploy-1",
      "source_port": "yes",
      "target_port": "in"
    },
    {
      "id": "link-3",
      "source": "army-1",
      "target": "delay-1",
      "source_port": "no",
      "target_port": "in"
    }
  ],
  "safety": {
    "minimum_trophy_floor": 0,
    "maximum_retry_attempts": 3,
    "disable_gem_spending": true,
    "require_army_readiness": true
  }
}
```

A valid workflow returns:

```json
{
  "valid": true,
  "errors": []
}
```

An invalid workflow returns structured errors. Each error contains:

- `code`: machine-readable error code
- `message`: human-readable description
- `field`: the workflow field associated with the error

```json
{
  "valid": false,
  "errors": [
    {
      "code": "DISCONNECTED_NODE",
      "message": "Node 'other-1' is not reachable from the start node.",
      "field": "nodes"
    }
  ]
}
```

## Supported Workflow Features

The node catalog includes 13 official wireframe node types:

- Manual Start
- Scheduled
- Army Ready
- Search Match
- Loot Condition
- Condition
- Loop
- Delay
- Custom Script
- Deploy Army
- Return & Retrain
- Village Management
- Upgrade Walls

The validator also supports legacy compatibility node types from existing clients:

- `start`
- `find_target`
- `deploy_troops`
- `stop`

Validation includes node configurations, source and target ports, duplicate nodes and connections, YES/NO branches, LOOP/EXIT branches, bounded loop subgraphs, disconnected nodes, and arbitrary cycle rejection.

## Run Tests

From the `backend` directory:

```powershell
python -m pytest -v
```

Run only the API tests:

```powershell
python -m pytest tests/test_api.py -v
```

Run only workflow and configuration validation tests:

```powershell
python -m pytest tests/test_validation.py -v
```

## Current Limitations

- No Clash of Clans game automation is implemented.
- Execution nodes are simulations; recovery applies to the persisted workflow simulation state, not live game state.
