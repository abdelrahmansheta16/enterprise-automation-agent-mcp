"""Instrumented Tool Executor - wraps MCP tool execution with telemetry and evidence collection."""

from __future__ import annotations

import logging
import time
from typing import Any

from app.mcp.client import MCPClientManager

logger = logging.getLogger(__name__)


class InstrumentedToolExecutor:
    """Wraps MCPClientManager.execute_tool with timing, logging, and evidence hooks."""

    def __init__(self, mcp_client: MCPClientManager):
        self._client = mcp_client
        self._execution_log: list[dict] = []

    async def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        workflow_run_id: str | None = None,
    ) -> dict[str, Any]:
        """Execute a tool with instrumentation.

        Returns dict with:
            - result: the tool output text
            - tool_name: name of tool called
            - server_name: which server handled it
            - duration_ms: execution time
            - success: whether it succeeded
            - error: error message if failed
        """
        tool_info = self._client._tools.get(tool_name, {})
        server_name = tool_info.get("server_name", "unknown")

        start = time.monotonic()
        execution_record = {
            "tool_name": tool_name,
            "server_name": server_name,
            "arguments": arguments,
            "workflow_run_id": workflow_run_id,
            "success": False,
            "result": None,
            "error": None,
            "duration_ms": 0,
        }

        try:
            result = await self._client.execute_tool(tool_name, arguments)
            execution_record["result"] = result
            execution_record["success"] = True
            return execution_record
        except Exception as e:
            execution_record["error"] = str(e)
            logger.error(f"Tool execution failed: {tool_name} - {e}")
            raise
        finally:
            execution_record["duration_ms"] = round(
                (time.monotonic() - start) * 1000, 2
            )
            self._execution_log.append(execution_record)

    def get_execution_log(self) -> list[dict]:
        return list(self._execution_log)

    def clear_log(self):
        self._execution_log.clear()
