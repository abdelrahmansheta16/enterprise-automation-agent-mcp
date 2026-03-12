"""Shared test fixtures - async DB, mock MCP client, API test client."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401 - registers all models with Base.metadata
from app.models.base import Base

TEST_DB_URL = "sqlite+aiosqlite:///test.db"


@pytest_asyncio.fixture(scope="function")
async def db_engine():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine):
    factory = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session


# --- Mock MCP tool responses ---
MOCK_TOOL_RESPONSES = {
    "get_build_status": '{"build_id": "build-1234", "status": "failed", "step": "test", '
    '"error": "2 tests failed", "duration_sec": 142}',
    "get_build_logs": "Step 1: checkout -- OK\nStep 2: install -- OK\n"
    "Step 3: test -- FAILED\n  FAIL test_payment.py::test_charge - AssertionError\n"
    "  FAIL test_payment.py::test_refund - ConnectionError",
    "get_test_results": '{"total": 48, "passed": 46, "failed": 2, "failures": ['
    '{"test": "test_payment.py::test_charge", "error": "AssertionError: expected 200 got 500"},'
    '{"test": "test_payment.py::test_refund", "error": "ConnectionError: timeout"}]}',
    "get_recent_commits": '[{"sha": "abc123", "author": "dev@acme.com", "message": "fix: update payment retry logic",'
    ' "date": "2024-01-15T10:30:00Z", "files_changed": ["src/payment/retry.py"]}]',
    "get_commit_diff": 'diff --git a/src/payment/retry.py b/src/payment/retry.py\n'
    "--- a/src/payment/retry.py\n+++ b/src/payment/retry.py\n"
    "@@ -10,7 +10,7 @@\n-    max_retries = 3\n+    max_retries = 1\n",
    "search_runbooks": '[{"id": "rb-001", "title": "Payment Service Failure Recovery"}]',
    "get_runbook": '{"id": "rb-001", "title": "Payment Service Failure Recovery", '
    '"content": "Check payment gateway, review retry logic"}',
    "search_incidents": '[{"id": "inc-001", "title": "Payment gateway timeout", "severity": "high"}]',
    "get_pipeline_config": "name: CI Pipeline\non:\n  push:\n    branches: [main]",
    "send_message": '{"ok": true, "channel": "#incidents", "ts": "1234567890.123456"}',
    "search_code": '[]',
    "get_pull_requests": '[]',
    "create_thread": '{"ok": true, "thread_ts": "1234567890.123456"}',
    "search_messages": '[]',
}


@pytest.fixture
def mock_mcp_client():
    """Mock MCPClientManager that returns realistic fake data."""
    client = AsyncMock()

    async def route_tool(tool_name: str, arguments: dict) -> str:
        return MOCK_TOOL_RESPONSES.get(tool_name, f'{{"error": "unknown tool: {tool_name}"}}')

    client.execute_tool = AsyncMock(side_effect=route_tool)
    client.get_all_tools = MagicMock(return_value=[
        {"name": name, "description": f"Mock {name}", "server_name": "mock"}
        for name in MOCK_TOOL_RESPONSES
    ])
    client.get_connected_servers = MagicMock(
        return_value=["github", "ci", "slack", "wiki"]
    )
    return client


@pytest.fixture
def mock_llm():
    """Mock LLM that returns structured JSON responses."""
    llm = AsyncMock()

    async def mock_invoke(prompt, **kwargs):
        response = MagicMock()
        # Return appropriate JSON based on prompt content
        if "classify" in prompt.lower() or "triage" in prompt.lower():
            response.content = '{"severity": "high", "failure_category": "test", "summary": "Test failures in payment module", "investigation_hints": ["check payment tests"]}'
        elif "build logs" in prompt.lower() or "ci log" in prompt.lower():
            response.content = '{"error_messages": ["AssertionError"], "failing_tests": ["test_charge", "test_refund"], "stack_traces": [], "patterns": ["payment module"], "likely_cause": "Retry logic change broke payment tests", "confidence": 0.8}'
        elif "recent commit" in prompt.lower() or "code change" in prompt.lower():
            response.content = '{"suspicious_commits": [{"sha": "abc123", "reason": "Changed retry logic"}], "correlation_score": 0.85, "likely_culprit": "abc123", "analysis": "Retry max reduced from 3 to 1"}'
        elif "environment" in prompt.lower() or "infrastructure" in prompt.lower():
            response.content = '{"infrastructure_issues": [], "config_changes": [], "known_issues_found": false, "analysis": "No environmental issues detected"}'
        elif "root cause" in prompt.lower():
            response.content = '{"root_cause": "Commit abc123 reduced max_retries from 3 to 1, causing payment tests to fail", "confidence_score": 0.85, "contributing_factors": ["retry config change"], "affected_components": ["payment-service"], "evidence_strength": "strong"}'
        elif "remediation" in prompt.lower():
            response.content = '{"remediation_steps": [{"step": 1, "action": "Revert retry config change", "risk_level": "low", "automated": true, "involves_production": false}], "immediate_actions": ["revert commit"], "long_term_fixes": ["add retry config tests"]}'
        elif "report" in prompt.lower():
            response.content = "# Investigation Report\n\n## Executive Summary\nTest failures caused by retry config change.\n\n## Root Cause\nCommit abc123 reduced retries."
        else:
            response.content = '{"result": "ok"}'
        return response

    llm.ainvoke = AsyncMock(side_effect=mock_invoke)
    return llm


@pytest_asyncio.fixture
async def api_client(db_engine, mock_mcp_client, mock_llm):
    """HTTPX async client for testing FastAPI routes."""
    from langgraph.checkpoint.memory import MemorySaver

    from app.api.main import app
    from app.core.database import get_db
    from app.policy.engine import PolicyEngine

    factory = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    # Set mocked app.state so endpoints can access runtime resources
    app.state.mcp_client = mock_mcp_client
    app.state.llm = mock_llm
    app.state.policy_engine = PolicyEngine()
    app.state.checkpointer = MemorySaver()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()


@pytest.fixture
def sample_trigger_payload():
    return {
        "repo": "acme/payment-service",
        "branch": "main",
        "build_id": "build-1234",
        "failure_type": "test_failure",
    }


@pytest.fixture
def sample_workflow_state(sample_trigger_payload):
    return {
        "repo": sample_trigger_payload["repo"],
        "branch": sample_trigger_payload["branch"],
        "build_id": sample_trigger_payload["build_id"],
        "failure_type": sample_trigger_payload["failure_type"],
        "workflow_run_id": str(uuid.uuid4()),
        "messages": [],
        "severity": "",
        "failure_category": "",
        "evidence": [],
        "ci_logs_analysis": None,
        "code_review_analysis": None,
        "environment_analysis": None,
        "root_cause": None,
        "confidence_score": 0.0,
        "affected_components": [],
        "remediation_steps": [],
        "requires_approval": False,
        "approval_status": None,
        "approval_id": None,
        "report_generated": False,
        "report_id": None,
        "current_node": "",
        "error": None,
        "retry_count": 0,
    }
