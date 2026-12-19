# Enterprise Automation Agent (MCP)

A production-style enterprise automation agent that connects to business systems through **Model Context Protocol (MCP)** and performs multi-step operational workflows using **LangGraph** orchestration.

The MVP use case is a **CI/CD Failure Investigation Agent** that fetches CI logs, inspects recent commits, synthesizes root causes, and posts reports — with human approval gates for risky actions.

```
Python 3.12+ | FastAPI | LangGraph | MCP SDK | PostgreSQL | Streamlit
```

## Architecture

```
                          ┌─────────────────────────────────────────────┐
                          │              FastAPI Backend                │
                          │                                             │
 ┌──────────┐   REST      │  ┌──────────────────────────────────────┐   │
 │ Streamlit├────────────►│  │       LangGraph Orchestrator         │   │
 │ Frontend │◄────────────┤  │                                      │   │
 └──────────┘             │  │  START → triage → log_analysis →     │   │
                          │  │  code_review → environment_check →   │   │
                          │  │  root_cause → remediation →          │   │
                          │  │  [approval_gate] → report → notify   │   │
                          │  └──────────┬──────────┬────────────────┘   │
                          │             │          │                     │
                          │  ┌──────────▼──┐  ┌───▼──────────────┐     │
                          │  │Policy Engine │  │  Evidence Store  │     │
                          │  │(auto/approve │  │  (per-node data  │     │
                          │  │ /block)      │  │   collection)    │     │
                          │  └─────────────┘  └──────────────────┘     │
                          └──────────┬─────────────────────────────────┘
                                     │ MCP Protocol (stdio)
                     ┌───────────────┼───────────────┐
                     │               │               │
              ┌──────▼──────┐ ┌──────▼──────┐ ┌──────▼──────┐
              │   GitHub    │ │   CI/CD     │ │   Slack     │
              │   Server    │ │   Server    │ │   Server    │
              │ (commits,   │ │ (builds,    │ │ (messages,  │
              │  diffs, PRs)│ │  logs,tests)│ │  threads)   │
              └─────────────┘ └─────────────┘ └─────────────┘
                              ┌──────────────┐
                              │  Wiki/KB     │
                              │  Server      │
                              │ (runbooks,   │
                              │  incidents)  │
                              └──────────────┘
```

## Features

- **MCP Integration** — Connects to multiple MCP servers (GitHub, CI/CD, Slack, Wiki) via stdio transport, discovers tools dynamically
- **LangGraph Workflow** — 9-node state machine with conditional edges, interrupt-based human-in-the-loop approval gates, and checkpointing
- **Policy Engine** — JSON condition DSL with dot-path field access, 6 operators (eq, neq, in, gt, lt, contains), priority-ordered first-match-wins evaluation
- **Human-in-the-Loop** — Approval gates for risky actions; workflows pause and resume after human decision
- **Evidence Collection** — Per-node evidence tracking with deduplication and structured markdown report generation
- **OpenTelemetry** — Instrumentation for FastAPI, SQLAlchemy, LangGraph nodes, and MCP tool calls (Jaeger-compatible)
- **Streamlit Dashboard** — 6-page UI for workflow management, approvals, MCP server status, policy CRUD, and report viewing
- **Docker Deployment** — Full docker-compose stack with PostgreSQL, Redis, API, frontend, and Jaeger

## Quickstart

### Prerequisites

- Python 3.12+
- PostgreSQL (or use Docker)
- Anthropic API key

### Option A: Docker (recommended)

```bash
cp .env.example .env
# Edit .env with your ANTHROPIC_API_KEY

docker-compose up --build
```

- API: http://localhost:8000
- Frontend: http://localhost:8501
- Jaeger: http://localhost:16686

### Option B: Local development

```bash
# Create virtual environment
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Set up environment
cp .env.example .env
# Edit .env with your ANTHROPIC_API_KEY and DATABASE_URL

# Initialize database
alembic upgrade head

# Start the API
uvicorn app.api.main:app --reload

# Start the frontend (separate terminal)
streamlit run app/frontend/streamlit_app.py
```

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Health check |
| `GET` | `/model-info` | API version, connected servers |
| `POST` | `/api/v1/workflows` | Trigger a new investigation |
| `GET` | `/api/v1/workflows` | List workflow runs |
| `GET` | `/api/v1/workflows/{id}` | Get workflow details |
| `POST` | `/api/v1/workflows/{id}/resume` | Resume after approval |
| `GET` | `/api/v1/approvals` | List pending approvals |
| `POST` | `/api/v1/approvals/{id}/decide` | Approve or reject |
| `GET` | `/api/v1/mcp-servers` | List MCP servers |
| `POST` | `/api/v1/mcp-servers` | Register a server |
| `POST` | `/api/v1/mcp-servers/{id}/refresh` | Reconnect and rediscover tools |
| `GET` | `/api/v1/tools` | List all discovered tools |
| `GET` | `/api/v1/policies` | List policies |
| `POST` | `/api/v1/policies` | Create a policy |
| `PUT` | `/api/v1/policies/{id}` | Update a policy |
| `DELETE` | `/api/v1/policies/{id}` | Delete a policy |
| `GET` | `/api/v1/reports/{id}` | Get investigation report |
| `GET` | `/api/v1/reports/{id}/markdown` | Get report as markdown |

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql+asyncpg://...` | Async database URL |
| `ANTHROPIC_API_KEY` | (required) | Claude API key |
| `LLM_MODEL` | `claude-sonnet-4-20250514` | Model for LLM calls |
| `MCP_SERVER_TIMEOUT` | `30` | MCP server connection timeout (s) |
| `AUTO_APPROVE_LOW_RISK` | `false` | Auto-approve low risk actions |
| `OTEL_ENABLED` | `false` | Enable OpenTelemetry tracing |
| `OTEL_ENDPOINT` | `http://localhost:4317` | OTLP exporter endpoint |
| `CORS_ORIGINS` | `*` | Allowed CORS origins |

## Testing

```bash
# Run all tests
pytest -v

# Run specific test file
pytest tests/test_api.py -v
pytest tests/test_graph.py -v
pytest tests/test_policy.py -v
```

Tests use SQLite (async) and mock MCP clients — no external services required.

## Project Structure

```
enterprise-automation-agent-mcp/
├── app/
│   ├── api/                  # FastAPI app, routes, schemas
│   │   ├── main.py           # App entry point, lifespan
│   │   ├── schemas.py        # Pydantic models
│   │   └── routes/           # Endpoint modules
│   ├── core/                 # Config, database, telemetry
│   ├── models/               # SQLAlchemy ORM models
│   ├── mcp/                  # MCP client + mock servers
│   │   ├── client.py         # MCPClientManager
│   │   └── servers/          # Mock GitHub/CI/Slack/Wiki
│   ├── graph/                # LangGraph workflow
│   │   ├── state.py          # InvestigationState TypedDict
│   │   ├── nodes/            # 9 graph nodes
│   │   ├── edges.py          # Conditional routing
│   │   └── builder.py        # Graph construction
│   ├── policy/               # Policy engine + default rules
│   ├── evidence/             # Evidence collection + reports
│   └── frontend/             # Streamlit dashboard
├── alembic/                  # Database migrations
├── tests/                    # pytest test suite
├── notebooks/                # Demo Jupyter notebooks
├── docker-compose.yml
└── requirements.txt
```

## Verified Execution Trace (PolicyEngine + 9-Node Graph)

```text
$ PYTHONPATH=. pytest -v
tests/test_policy.py::TestPolicyConditions::test_in_operator PASSED
tests/test_policy.py::TestNestedFieldAccess::test_dot_path_access PASSED
tests/test_graph.py::test_remediation_node_with_high_severity_requires_approval PASSED
tests/test_graph.py::test_report_generator_node PASSED
tests/test_integration.py::test_full_workflow_api_lifecycle PASSED
tests/test_integration.py::test_approval_api_lifecycle PASSED
============================== 80 passed in 1.58s ==============================
```

Sample deterministic policy decision flow during an incident investigation:

```text
triage -> log_analysis (MCP: ci/cd) -> code_review (MCP: github) -> environment_check (MCP: wiki)
  -> root_cause (confidence=0.91, severity="high")
  -> remediation (remediation.involves_production=true)
  -> PolicyEngine match: rule="prod_remediation_gate" -> action="approve" (LangGraph interrupt)
  -> [Human approves via /api/v1/approvals/{id}/decide]
  -> report_generator -> notify (MCP: slack)
```

## License

MIT — see [LICENSE](./LICENSE).
