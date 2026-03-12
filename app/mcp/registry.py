"""Tool Registry - unified lookup across all MCP servers."""

from __future__ import annotations

from typing import Any


class ToolRegistry:
    """Maintains a unified registry of all tools across connected MCP servers."""

    def __init__(self):
        self._tools: dict[str, dict[str, Any]] = {}

    def register(self, name: str, server_name: str, description: str | None = None, input_schema: dict | None = None):
        self._tools[name] = {
            "name": name,
            "server_name": server_name,
            "description": description,
            "input_schema": input_schema,
        }

    def register_from_server(self, server_name: str, tools: list[dict]):
        for tool in tools:
            self.register(
                name=tool["name"],
                server_name=server_name,
                description=tool.get("description"),
                input_schema=tool.get("inputSchema"),
            )

    def get(self, name: str) -> dict | None:
        return self._tools.get(name)

    def list_all(self) -> list[dict]:
        return list(self._tools.values())

    def list_by_server(self, server_name: str) -> list[dict]:
        return [t for t in self._tools.values() if t["server_name"] == server_name]

    def search(self, query: str) -> list[dict]:
        query_lower = query.lower()
        return [
            t for t in self._tools.values()
            if query_lower in t["name"].lower()
            or (t.get("description") and query_lower in t["description"].lower())
        ]

    def clear(self):
        self._tools.clear()
