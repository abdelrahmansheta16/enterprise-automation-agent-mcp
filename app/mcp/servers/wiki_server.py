"""Wiki MCP Server - connects to GitHub Issues + Repository Content for runbooks and incidents."""

import asyncio
import base64
import json
import logging
import os

import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from _http_utils import api_get, format_error

logger = logging.getLogger(__name__)

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
WIKI_REPO = os.environ.get("WIKI_REPO", "")

if not GITHUB_TOKEN:
    logger.warning("GITHUB_TOKEN not set — Wiki API calls will fail")
if not WIKI_REPO:
    logger.warning("WIKI_REPO not set — Wiki searches will return empty results")

http_client = httpx.AsyncClient(
    base_url="https://api.github.com",
    headers={
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "enterprise-automation-agent",
    },
    timeout=15.0,
)

server = Server("wiki")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="search_runbooks",
            description="Search internal runbooks by query",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query for runbooks"},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="get_runbook",
            description="Get a specific runbook by ID",
            inputSchema={
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "Runbook path (e.g. docs/runbook.md)"},
                },
                "required": ["id"],
            },
        ),
        Tool(
            name="search_incidents",
            description="Search past incident reports",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query for past incidents"},
                },
                "required": ["query"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    try:
        if name == "search_runbooks":
            return await _search_runbooks(arguments)
        elif name == "get_runbook":
            return await _get_runbook(arguments)
        elif name == "search_incidents":
            return await _search_incidents(arguments)
        return [TextContent(type="text", text=f"Unknown tool: {name}")]
    except Exception as e:
        logger.error("Tool %s failed: %s", name, e)
        return [TextContent(type="text", text=format_error(name, e))]


async def _search_runbooks(args: dict) -> list[TextContent]:
    query = args["query"]

    if not WIKI_REPO:
        return [TextContent(type="text", text=json.dumps([]))]

    # Search markdown files in the wiki repo
    try:
        resp = await api_get(
            http_client,
            "/search/code",
            params={"q": f"{query} repo:{WIKI_REPO} extension:md"},
        )
        data = resp.json()

        results = []
        for item in data.get("items", [])[:10]:
            name = item["name"].replace(".md", "").replace("-", " ").replace("_", " ").title()
            results.append({
                "id": item["path"],
                "title": name,
                "tags": [],
            })

        return [TextContent(type="text", text=json.dumps(results, indent=2))]

    except httpx.HTTPStatusError:
        # Fallback: list repo contents and filter by name
        return await _search_runbooks_fallback(query)


async def _search_runbooks_fallback(query: str) -> list[TextContent]:
    """Fallback when code search API is unavailable or returns no results."""
    try:
        resp = await api_get(http_client, f"/repos/{WIKI_REPO}/contents/")
        files = resp.json()

        results = []
        query_lower = query.lower()
        for f in files:
            if f["type"] == "file" and f["name"].endswith(".md"):
                name_lower = f["name"].lower()
                if query_lower in name_lower or any(word in name_lower for word in query_lower.split()):
                    title = f["name"].replace(".md", "").replace("-", " ").replace("_", " ").title()
                    results.append({
                        "id": f["path"],
                        "title": title,
                        "tags": [],
                    })

        return [TextContent(type="text", text=json.dumps(results, indent=2))]
    except Exception:
        return [TextContent(type="text", text=json.dumps([]))]


async def _get_runbook(args: dict) -> list[TextContent]:
    rb_id = args["id"]

    if not WIKI_REPO:
        return [TextContent(type="text", text=f"Runbook {rb_id} not found (WIKI_REPO not configured)")]

    try:
        resp = await api_get(http_client, f"/repos/{WIKI_REPO}/contents/{rb_id}")
        data = resp.json()

        content = base64.b64decode(data["content"]).decode("utf-8")

        # Extract title from first markdown heading
        title = data["name"].replace(".md", "").replace("-", " ").title()
        for line in content.split("\n"):
            if line.startswith("# "):
                title = line[2:].strip()
                break

        result = {
            "id": rb_id,
            "title": title,
            "tags": [],
            "content": content,
        }

        return [TextContent(type="text", text=json.dumps(result, indent=2))]
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return [TextContent(type="text", text=f"Runbook {rb_id} not found")]
        raise


async def _search_incidents(args: dict) -> list[TextContent]:
    query = args["query"]

    if not WIKI_REPO:
        return [TextContent(type="text", text=json.dumps([]))]

    try:
        resp = await api_get(
            http_client,
            "/search/issues",
            params={"q": f"{query} repo:{WIKI_REPO} label:incident"},
        )
        data = resp.json()

        results = []
        for issue in data.get("items", [])[:10]:
            # Extract severity from labels
            severity = "medium"
            affected = []
            for label in issue.get("labels", []):
                label_name = label["name"].lower()
                if label_name in ("low", "medium", "high", "critical"):
                    severity = label_name
                elif label_name.startswith("service:"):
                    affected.append(label_name.replace("service:", ""))

            results.append({
                "id": f"inc-{issue['number']}",
                "title": issue["title"],
                "severity": severity,
                "date": issue["created_at"][:10],
                "root_cause": (issue.get("body") or "")[:500],
                "resolution": "",
                "affected_services": affected,
            })

        return [TextContent(type="text", text=json.dumps(results, indent=2))]
    except Exception as e:
        logger.error("Incident search failed: %s", e)
        return [TextContent(type="text", text=json.dumps([]))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
