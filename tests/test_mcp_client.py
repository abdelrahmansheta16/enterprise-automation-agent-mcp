"""Tests for MCP client manager and tool registry."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.mcp.client import MCPClientManager
from app.mcp.registry import ToolRegistry
from app.mcp.tool_executor import InstrumentedToolExecutor


# --- ToolRegistry tests ---

class TestToolRegistry:
    def test_register_server_tools(self):
        registry = ToolRegistry()
        tools = [
            {"name": "get_status", "description": "Get build status"},
            {"name": "get_logs", "description": "Get build logs"},
        ]
        registry.register_from_server("ci", tools)

        assert len(registry.list_all()) == 2
        assert registry.get("get_status") is not None
        assert registry.get("get_status")["server_name"] == "ci"

    def test_get_tools_by_server(self):
        registry = ToolRegistry()
        registry.register_from_server("ci", [
            {"name": "get_status", "description": "Status"},
        ])
        registry.register_from_server("github", [
            {"name": "get_commits", "description": "Commits"},
        ])

        ci_tools = registry.list_by_server("ci")
        assert len(ci_tools) == 1
        assert ci_tools[0]["name"] == "get_status"

    def test_clear_registry(self):
        registry = ToolRegistry()
        registry.register_from_server("ci", [
            {"name": "get_status", "description": "Status"},
        ])
        registry.clear()
        assert len(registry.list_all()) == 0
        assert registry.get("get_status") is None

    def test_unknown_tool(self):
        registry = ToolRegistry()
        assert registry.get("nonexistent") is None

    def test_search_tools(self):
        registry = ToolRegistry()
        registry.register_from_server("ci", [
            {"name": "get_build_status", "description": "Get build status"},
            {"name": "get_build_logs", "description": "Get build logs"},
        ])
        registry.register_from_server("github", [
            {"name": "get_commits", "description": "Get recent commits"},
        ])
        results = registry.search("build")
        assert len(results) == 2


# --- InstrumentedToolExecutor tests ---

@pytest.mark.asyncio
async def test_executor_logs_success(mock_mcp_client):
    executor = InstrumentedToolExecutor(mock_mcp_client)
    mock_mcp_client._tools = {"get_build_status": {"server_name": "ci"}}

    result = await executor.execute("get_build_status", {"build_id": "123"})

    assert result["success"] is True
    assert result["tool_name"] == "get_build_status"
    assert result["server_name"] == "ci"
    assert result["duration_ms"] >= 0
    assert result["error"] is None

    log = executor.get_execution_log()
    assert len(log) == 1


@pytest.mark.asyncio
async def test_executor_logs_failure(mock_mcp_client):
    mock_mcp_client.execute_tool.side_effect = ConnectionError("Server down")
    mock_mcp_client._tools = {"bad_tool": {"server_name": "ci"}}

    executor = InstrumentedToolExecutor(mock_mcp_client)
    with pytest.raises(ConnectionError):
        await executor.execute("bad_tool", {})

    log = executor.get_execution_log()
    assert len(log) == 1
    assert log[0]["success"] is False
    assert "Server down" in log[0]["error"]


@pytest.mark.asyncio
async def test_executor_clear_log(mock_mcp_client):
    mock_mcp_client._tools = {"get_build_status": {"server_name": "ci"}}
    executor = InstrumentedToolExecutor(mock_mcp_client)
    await executor.execute("get_build_status", {"build_id": "123"})

    assert len(executor.get_execution_log()) == 1
    executor.clear_log()
    assert len(executor.get_execution_log()) == 0


# --- MCPClientManager timeout tests ---


@pytest.mark.asyncio
async def test_execute_tool_timeout():
    """Tool execution should raise TimeoutError when server hangs."""
    client = MCPClientManager(tool_timeout=0.1)

    # Simulate a connected server with a slow tool
    mock_session = MagicMock()

    async def slow_call(*args, **kwargs):
        await asyncio.sleep(5)

    mock_session.call_tool = AsyncMock(side_effect=slow_call)
    client._sessions["test_server"] = mock_session
    client._tools["slow_tool"] = {"server_name": "test_server", "schema": {}}

    with pytest.raises(TimeoutError, match="timed out"):
        await client.execute_tool("slow_tool", {})


@pytest.mark.asyncio
async def test_execute_tool_not_found():
    """Should raise ValueError for unknown tools."""
    client = MCPClientManager()
    with pytest.raises(ValueError, match="not found"):
        await client.execute_tool("nonexistent_tool", {})
