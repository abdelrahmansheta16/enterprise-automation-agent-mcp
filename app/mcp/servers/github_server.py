"""GitHub MCP Server - connects to real GitHub REST API."""

import asyncio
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
if not GITHUB_TOKEN:
    logger.warning("GITHUB_TOKEN not set — GitHub API calls will fail")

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

server = Server("github")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="get_recent_commits",
            description="Get recent commits for a repository branch",
            inputSchema={
                "type": "object",
                "properties": {
                    "repo": {"type": "string", "description": "Repository name (org/repo)"},
                    "branch": {"type": "string", "description": "Branch name", "default": "main"},
                    "limit": {"type": "integer", "description": "Max commits to return", "default": 10},
                },
                "required": ["repo"],
            },
        ),
        Tool(
            name="get_commit_diff",
            description="Get the diff for a specific commit",
            inputSchema={
                "type": "object",
                "properties": {
                    "repo": {"type": "string", "description": "Repository name"},
                    "commit_sha": {"type": "string", "description": "Commit SHA"},
                },
                "required": ["repo", "commit_sha"],
            },
        ),
        Tool(
            name="get_pull_requests",
            description="List pull requests for a repository",
            inputSchema={
                "type": "object",
                "properties": {
                    "repo": {"type": "string", "description": "Repository name"},
                    "state": {"type": "string", "description": "PR state filter", "default": "closed"},
                },
                "required": ["repo"],
            },
        ),
        Tool(
            name="search_code",
            description="Search code in a repository",
            inputSchema={
                "type": "object",
                "properties": {
                    "repo": {"type": "string", "description": "Repository name"},
                    "query": {"type": "string", "description": "Search query"},
                },
                "required": ["repo", "query"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    try:
        if name == "get_recent_commits":
            return await _get_recent_commits(arguments)
        elif name == "get_commit_diff":
            return await _get_commit_diff(arguments)
        elif name == "get_pull_requests":
            return await _get_pull_requests(arguments)
        elif name == "search_code":
            return await _search_code(arguments)
        return [TextContent(type="text", text=f"Unknown tool: {name}")]
    except Exception as e:
        logger.error("Tool %s failed: %s", name, e)
        return [TextContent(type="text", text=format_error(name, e))]


async def _get_recent_commits(args: dict) -> list[TextContent]:
    repo = args["repo"]
    branch = args.get("branch", "main")
    limit = args.get("limit", 10)

    resp = await api_get(http_client, f"/repos/{repo}/commits", params={
        "sha": branch,
        "per_page": limit,
    })
    raw_commits = resp.json()

    commits = []
    for c in raw_commits:
        commits.append({
            "sha": c["sha"][:8],
            "message": c["commit"]["message"].split("\n")[0],
            "author": c["commit"]["author"].get("email", "unknown"),
            "date": c["commit"]["author"].get("date", ""),
            "files_changed": [],
        })

    return [TextContent(type="text", text=json.dumps(commits, indent=2))]


async def _get_commit_diff(args: dict) -> list[TextContent]:
    repo = args["repo"]
    sha = args["commit_sha"]

    resp = await http_client.get(
        f"/repos/{repo}/commits/{sha}",
        headers={"Accept": "application/vnd.github.v3.diff"},
    )
    resp.raise_for_status()

    diff_text = resp.text
    # Truncate very large diffs
    if len(diff_text) > 10000:
        diff_text = diff_text[:10000] + "\n... (diff truncated)"

    return [TextContent(type="text", text=diff_text)]


async def _get_pull_requests(args: dict) -> list[TextContent]:
    repo = args["repo"]
    state = args.get("state", "closed")

    resp = await api_get(http_client, f"/repos/{repo}/pulls", params={
        "state": state,
        "per_page": 20,
        "sort": "updated",
        "direction": "desc",
    })
    raw_prs = resp.json()

    prs = []
    for pr in raw_prs:
        prs.append({
            "number": pr["number"],
            "title": pr["title"],
            "author": pr["user"]["login"],
            "state": "merged" if pr.get("merged_at") else pr["state"],
            "merged_at": pr.get("merged_at"),
            "head_sha": pr["head"]["sha"][:8],
        })

    return [TextContent(type="text", text=json.dumps(prs, indent=2))]


async def _search_code(args: dict) -> list[TextContent]:
    repo = args["repo"]
    query = args["query"]

    resp = await api_get(
        http_client,
        "/search/code",
        params={"q": f"{query} repo:{repo}"},
        headers={"Accept": "application/vnd.github.text-match+json"},
    )
    data = resp.json()

    results = []
    for item in data.get("items", [])[:10]:
        fragment = ""
        if item.get("text_matches"):
            fragment = item["text_matches"][0].get("fragment", "")
        results.append({
            "file": item["path"],
            "line": 0,
            "content": fragment or f"Match in {item['path']}",
        })

    return [TextContent(type="text", text=json.dumps(results, indent=2))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
