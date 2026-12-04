# Visual Workflow Builder Backend

A beginner-friendly Python and FastAPI backend for Feature 1: Visual Workflow Builder.

This backend provides:

- A health check endpoint
- A node catalog API
- Pydantic workflow schemas
- Workflow graph validation
- Structured validation responses

This phase does not use a database or implement Clash of Clans automation.

## Setup

From the repository root:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Run

```powershell
cd backend
uvicorn app.main:app --reload
```

Open:

- API documentation: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health
- Node catalog: http://127.0.0.1:8000/api/nodes

## Test

```powershell
cd backend
pytest -v
```

## Validate a Workflow

Send a `POST` request to `http://127.0.0.1:8000/api/workflows/validate`:

```json
{
  "name": "Simple raid",
  "nodes": [
    {"id": "start-1", "type": "start"},
    {"id": "stop-1", "type": "stop"}
  ],
  "connections": [
    {"id": "link-1", "source": "start-1", "target": "stop-1"}
  ]
}
```

A valid workflow returns `{"valid": true, "errors": []}`. An invalid workflow returns a list of structured errors containing `code`, `message`, and `field`.

## Project Structure

```text
backend/
├── app/
│   ├── api/                 # HTTP routes
│   ├── schemas/             # Pydantic request and response models
│   ├── services/            # Catalog and workflow validation logic
│   └── main.py              # FastAPI application
├── tests/                   # API and service tests
├── requirements.txt
└── README.md
```
