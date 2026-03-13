"""MCP Client Manager - connects to multiple MCP servers and provides unified tool execution."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

logger = logging.getLogger(__name__)

# Default tool execution timeout (seconds)
DEFAULT_TOOL_TIMEOUT = 30

# Base path for MCP server scripts
SERVERS_DIR = Path(__file__).parent / "servers"

DEFAULT_SERVERS = {
    "github": {
        "command": sys.executable,
        "args": [str(SERVERS_DIR / "github_server.py")],
    },
    "ci": {
        "command": sys.executable,
        "args": [str(SERVERS_DIR / "ci_server.py")],
    },
    "slack": {
        "command": sys.executable,
        "args": [str(SERVERS_DIR / "slack_server.py")],
    },
    "wiki": {
        "command": sys.executable,
        "args": [str(SERVERS_DIR / "wiki_server.py")],
    },
}


class MCPClientManager:
    """Manages connections to multiple MCP servers with unified tool execution."""

    def __init__(self, tool_timeout: int = DEFAULT_TOOL_TIMEOUT):
        self._sessions: dict[str, ClientSession] = {}
        self._stdio_contexts: dict[str, Any] = {}  # stdio_client context managers
        self._tools: dict[str, dict] = {}  # tool_name -> {server_name, schema}
        self._server_tools: dict[str, list[dict]] = {}  # server_name -> [tool_info]
        self._tool_timeout = tool_timeout

    async def connect_server(
        self,
        name: str,
        command: str,
        args: list[str] | None = None,
        env: dict[str, str] | None = None,
    ) -> list[dict]:
        """Connect to an MCP server via stdio and discover its tools."""
        if name in self._sessions:
            logger.info(f"Server '{name}' already connected, reconnecting...")
            await self.disconnect_server(name)

        server_params = StdioServerParameters(
            command=command,
            args=args or [],
            env=env,
        )

        # Create stdio client context — store it for proper cleanup
        stdio_ctx = stdio_client(server_params)
        read, write = await stdio_ctx.__aenter__()
        session = ClientSession(read, write)
        await session.__aenter__()
        await session.initialize()

        self._sessions[name] = session
        self._stdio_contexts[name] = stdio_ctx

        # Discover tools
        tools_result = await session.list_tools()
        tool_list = []
        for tool in tools_result.tools:
            tool_info = {
                "name": tool.name,
                "description": tool.description,
                "inputSchema": tool.inputSchema if hasattr(tool, "inputSchema") else {},
                "server_name": name,
            }
            tool_list.append(tool_info)
            self._tools[tool.name] = {
                "server_name": name,
                "schema": tool_info,
            }

        self._server_tools[name] = tool_list
        logger.info(f"Connected to '{name}': discovered {len(tool_list)} tools")
        return tool_list

    async def connect_defaults(self) -> dict[str, list[dict]]:
        """Connect to all default MCP servers, passing current env vars to subprocesses."""
        results = {}
        for name, params in DEFAULT_SERVERS.items():
            try:
                tools = await self.connect_server(
                    name=name,
                    command=params["command"],
                    args=params.get("args", []),
                    env=dict(os.environ),
                )
                results[name] = tools
            except Exception as e:
                logger.error(f"Failed to connect to '{name}': {e}")
                results[name] = []
        return results

    async def execute_tool(self, tool_name: str, arguments: dict[str, Any]) -> str:
        """Execute a tool by name, routing to the correct server."""
        if tool_name not in self._tools:
            raise ValueError(f"Tool '{tool_name}' not found. Available: {list(self._tools.keys())}")

        server_name = self._tools[tool_name]["server_name"]
        session = self._sessions.get(server_name)
        if not session:
            raise ConnectionError(f"Server '{server_name}' is not connected")

        try:
            result = await asyncio.wait_for(
                session.call_tool(tool_name, arguments),
                timeout=self._tool_timeout,
            )
        except asyncio.TimeoutError:
            raise TimeoutError(
                f"Tool '{tool_name}' on server '{server_name}' timed out after {self._tool_timeout}s"
            )

        # Extract text content from result
        texts = []
        for content in result.content:
            if hasattr(content, "text"):
                texts.append(content.text)
        return "\n".join(texts)

    def get_all_tools(self) -> list[dict]:
        """Get a list of all available tools across all servers."""
        all_tools = []
        for tools in self._server_tools.values():
            all_tools.extend(tools)
        return all_tools

    def get_server_tools(self, server_name: str) -> list[dict]:
        """Get tools for a specific server."""
        return self._server_tools.get(server_name, [])

    def get_connected_servers(self) -> list[str]:
        """Get list of connected server names."""
        return list(self._sessions.keys())

    async def disconnect_server(self, name: str):
        """Disconnect a specific server."""
        session = self._sessions.pop(name, None)
        if session:
            try:
                await session.__aexit__(None, None, None)
            except Exception:
                pass

        # Clean up the stdio subprocess context
        stdio_ctx = self._stdio_contexts.pop(name, None)
        if stdio_ctx:
            try:
                await stdio_ctx.__aexit__(None, None, None)
            except Exception:
                pass

        self._server_tools.pop(name, None)

        # Remove tools belonging to this server
        to_remove = [t for t, info in self._tools.items() if info["server_name"] == name]
        for t in to_remove:
            del self._tools[t]

    async def disconnect_all(self):
        """Disconnect all servers."""
        for name in list(self._sessions.keys()):
            await self.disconnect_server(name)
