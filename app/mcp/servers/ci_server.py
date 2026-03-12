"""Mock CI/CD MCP Server - simulates CI pipeline system for investigation."""

import json
from datetime import datetime, timedelta, timezone

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

server = Server("ci-mock")

MOCK_BUILDS = {
    "build-1234": {
        "id": "build-1234",
        "repo": "acme/payment-service",
        "branch": "main",
        "commit_sha": "a1b2c3d4",
        "status": "failed",
        "trigger": "push",
        "started_at": (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat(),
        "finished_at": (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat(),
        "steps": [
            {"name": "checkout", "status": "passed", "duration_s": 5},
            {"name": "install_deps", "status": "passed", "duration_s": 62},
            {"name": "lint", "status": "passed", "duration_s": 15},
            {"name": "unit_tests", "status": "failed", "duration_s": 120},
            {"name": "integration_tests", "status": "skipped", "duration_s": 0},
            {"name": "deploy", "status": "skipped", "duration_s": 0},
        ],
    },
    "build-1233": {
        "id": "build-1233",
        "repo": "acme/payment-service",
        "branch": "main",
        "commit_sha": "e5f6g7h8",
        "status": "passed",
        "trigger": "push",
        "started_at": (datetime.now(timezone.utc) - timedelta(hours=6)).isoformat(),
        "finished_at": (datetime.now(timezone.utc) - timedelta(hours=5, minutes=50)).isoformat(),
        "steps": [
            {"name": "checkout", "status": "passed", "duration_s": 4},
            {"name": "install_deps", "status": "passed", "duration_s": 58},
            {"name": "lint", "status": "passed", "duration_s": 14},
            {"name": "unit_tests", "status": "passed", "duration_s": 95},
            {"name": "integration_tests", "status": "passed", "duration_s": 180},
            {"name": "deploy", "status": "passed", "duration_s": 45},
        ],
    },
}

MOCK_BUILD_LOGS = {
    "build-1234": {
        "full": """[2024-01-15 10:00:00] Starting build build-1234
[2024-01-15 10:00:05] Step: checkout - OK
[2024-01-15 10:01:07] Step: install_deps - OK (62s)
[2024-01-15 10:01:22] Step: lint - OK (15s)
[2024-01-15 10:01:22] Step: unit_tests - RUNNING
[2024-01-15 10:02:15] FAIL: test_payment_retry_on_connection_error (tests/test_payment.py:78)
    AssertionError: Expected PaymentError to be raised after 3 retries, but ConnectionError was propagated

    Traceback:
      File "tests/test_payment.py", line 82, in test_payment_retry_on_connection_error
        with pytest.raises(PaymentError):
      File "src/services/payment.py", line 53, in process_payment
        raise
    ConnectionError: Connection refused by gateway at payment.example.com:443

[2024-01-15 10:02:45] FAIL: test_payment_idempotency (tests/test_payment.py:95)
    AssertionError: Payment processed twice for same idempotency key
    Expected call count: 1, Actual: 2

    Traceback:
      File "tests/test_payment.py", line 100, in test_payment_idempotency
        assert mock_gateway.charge.call_count == 1

[2024-01-15 10:03:22] Step: unit_tests - FAILED (120s)
  2 tests failed, 45 passed, 0 skipped
[2024-01-15 10:03:22] Skipping remaining steps due to failure
[2024-01-15 10:03:22] Build FAILED""",
        "unit_tests": """Running pytest tests/
============================= test session starts ==============================
collected 47 items

tests/test_payment.py::test_process_payment_success PASSED
tests/test_payment.py::test_process_payment_invalid_amount PASSED
tests/test_payment.py::test_payment_retry_on_connection_error FAILED
tests/test_payment.py::test_payment_idempotency FAILED
tests/test_payment.py::test_payment_currency_validation PASSED
... (42 more passed)

=========================== short test summary info ============================
FAILED tests/test_payment.py::test_payment_retry_on_connection_error
FAILED tests/test_payment.py::test_payment_idempotency
========================= 2 failed, 45 passed ================================""",
    },
}

MOCK_TEST_RESULTS = {
    "build-1234": {
        "total": 47,
        "passed": 45,
        "failed": 2,
        "skipped": 0,
        "failures": [
            {
                "test_name": "test_payment_retry_on_connection_error",
                "file": "tests/test_payment.py",
                "line": 78,
                "error": "AssertionError: Expected PaymentError to be raised after 3 retries, but ConnectionError was propagated",
                "traceback": "ConnectionError: Connection refused by gateway at payment.example.com:443",
            },
            {
                "test_name": "test_payment_idempotency",
                "file": "tests/test_payment.py",
                "line": 95,
                "error": "AssertionError: Payment processed twice for same idempotency key",
                "traceback": "Expected call count: 1, Actual: 2",
            },
        ],
    },
}

MOCK_PIPELINE_CONFIG = """name: CI/CD Pipeline
on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Install deps
        run: pip install -r requirements.txt
      - name: Lint
        run: ruff check src/
      - name: Unit Tests
        run: pytest tests/ -v --tb=short
      - name: Integration Tests
        run: pytest tests/integration/ -v
      - name: Deploy
        if: github.ref == 'refs/heads/main'
        run: ./scripts/deploy.sh
"""


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="get_build_status",
            description="Get build metadata and status",
            inputSchema={
                "type": "object",
                "properties": {
                    "build_id": {"type": "string", "description": "Build ID"},
                },
                "required": ["build_id"],
            },
        ),
        Tool(
            name="get_build_logs",
            description="Get build logs, optionally for a specific step",
            inputSchema={
                "type": "object",
                "properties": {
                    "build_id": {"type": "string", "description": "Build ID"},
                    "step": {"type": "string", "description": "Step name (optional)"},
                },
                "required": ["build_id"],
            },
        ),
        Tool(
            name="get_test_results",
            description="Get detailed test results for a build",
            inputSchema={
                "type": "object",
                "properties": {
                    "build_id": {"type": "string", "description": "Build ID"},
                },
                "required": ["build_id"],
            },
        ),
        Tool(
            name="get_pipeline_config",
            description="Get the CI/CD pipeline configuration for a repository",
            inputSchema={
                "type": "object",
                "properties": {
                    "repo": {"type": "string", "description": "Repository name"},
                },
                "required": ["repo"],
            },
        ),
        Tool(
            name="list_recent_builds",
            description="List recent builds for a repository",
            inputSchema={
                "type": "object",
                "properties": {
                    "repo": {"type": "string", "description": "Repository name"},
                    "limit": {"type": "integer", "default": 10},
                },
                "required": ["repo"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "get_build_status":
        build_id = arguments.get("build_id", "")
        build = MOCK_BUILDS.get(build_id)
        if not build:
            return [TextContent(type="text", text=f"Build {build_id} not found")]
        return [TextContent(type="text", text=json.dumps(build, indent=2))]

    elif name == "get_build_logs":
        build_id = arguments.get("build_id", "")
        step = arguments.get("step")
        logs = MOCK_BUILD_LOGS.get(build_id, {})
        if step and step in logs:
            return [TextContent(type="text", text=logs[step])]
        return [TextContent(type="text", text=logs.get("full", f"No logs for {build_id}"))]

    elif name == "get_test_results":
        build_id = arguments.get("build_id", "")
        results = MOCK_TEST_RESULTS.get(build_id)
        if not results:
            return [TextContent(type="text", text=f"No test results for {build_id}")]
        return [TextContent(type="text", text=json.dumps(results, indent=2))]

    elif name == "get_pipeline_config":
        return [TextContent(type="text", text=MOCK_PIPELINE_CONFIG)]

    elif name == "list_recent_builds":
        builds = list(MOCK_BUILDS.values())
        return [TextContent(type="text", text=json.dumps(builds, indent=2))]

    return [TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
