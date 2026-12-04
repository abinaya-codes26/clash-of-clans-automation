# Visual Workflow Builder Backend

This directory contains the Python and FastAPI backend for Feature 1: Visual Workflow Builder.

The backend provides node catalog information and validates workflow JSON without executing workflows or storing data.

## Technology

- Python
- FastAPI
- Pydantic
- Uvicorn
- HTTPX and pytest for tests

## Project Structure

```text
backend/
├── app/
│   ├── api/
│   │   ├── node_routes.py
│   │   └── workflow_routes.py
│   ├── schemas/
│   │   ├── nodes.py
│   │   └── workflow.py
│   ├── services/
│   │   ├── node_catalog.py
│   │   └── workflow_validation.py
│   └── main.py
├── tests/
│   ├── test_api.py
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

- No PostgreSQL, SQLite, Redis, or other database integration is implemented.
- No Clash of Clans game automation is implemented.
- The backend defines and validates workflows but does not execute raid actions or recover game state.
