"""CI/CD MCP Server - connects to real GitHub Actions API."""

import asyncio
import base64
import io
import json
import logging
import os
import re
import zipfile

import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from _http_utils import api_get, format_error

logger = logging.getLogger(__name__)

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
DEFAULT_REPO = os.environ.get("GITHUB_DEFAULT_REPO", "")

if not GITHUB_TOKEN:
    logger.warning("GITHUB_TOKEN not set — GitHub Actions API calls will fail")

http_client = httpx.AsyncClient(
    base_url="https://api.github.com",
    headers={
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "enterprise-automation-agent",
    },
    timeout=30.0,
)

server = Server("ci")


def _parse_build_id(build_id: str) -> str:
    """Extract numeric run ID from build_id. Accepts '12345' or 'build-12345'."""
    if build_id.isdigit():
        return build_id
    match = re.match(r"build-(\d+)", build_id)
    if match:
        return match.group(1)
    return build_id


def _map_status(status: str, conclusion: str | None) -> str:
    """Map GitHub Actions status/conclusion to our standard status."""
    if status == "in_progress":
        return "running"
    if status == "queued":
        return "pending"
    if conclusion == "success":
        return "passed"
    if conclusion == "failure":
        return "failed"
    if conclusion == "cancelled":
        return "cancelled"
    return conclusion or status


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="get_build_status",
            description="Get build metadata and status",
            inputSchema={
                "type": "object",
                "properties": {
                    "build_id": {"type": "string", "description": "Build/run ID"},
                    "repo": {"type": "string", "description": "Repository (org/repo). Uses GITHUB_DEFAULT_REPO if omitted."},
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
                    "build_id": {"type": "string", "description": "Build/run ID"},
                    "step": {"type": "string", "description": "Step name (optional)"},
                    "repo": {"type": "string", "description": "Repository (optional)"},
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
                    "build_id": {"type": "string", "description": "Build/run ID"},
                    "repo": {"type": "string", "description": "Repository (optional)"},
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
    try:
        if name == "get_build_status":
            return await _get_build_status(arguments)
        elif name == "get_build_logs":
            return await _get_build_logs(arguments)
        elif name == "get_test_results":
            return await _get_test_results(arguments)
        elif name == "get_pipeline_config":
            return await _get_pipeline_config(arguments)
        elif name == "list_recent_builds":
            return await _list_recent_builds(arguments)
        return [TextContent(type="text", text=f"Unknown tool: {name}")]
    except Exception as e:
        logger.error("Tool %s failed: %s", name, e)
        return [TextContent(type="text", text=format_error(name, e))]


async def _get_build_status(args: dict) -> list[TextContent]:
    repo = args.get("repo") or DEFAULT_REPO
    if not repo:
        return [TextContent(type="text", text='{"error": "No repo specified and GITHUB_DEFAULT_REPO not set"}')]

    run_id = _parse_build_id(args["build_id"])

    # Fetch run details
    resp = await api_get(http_client, f"/repos/{repo}/actions/runs/{run_id}")
    run = resp.json()

    # Fetch jobs for step info
    jobs_resp = await api_get(http_client, f"/repos/{repo}/actions/runs/{run_id}/jobs")
    jobs = jobs_resp.json().get("jobs", [])

    steps = []
    for job in jobs:
        for step in job.get("steps", []):
            duration = 0
            if step.get("started_at") and step.get("completed_at"):
                from datetime import datetime
                start = datetime.fromisoformat(step["started_at"].replace("Z", "+00:00"))
                end = datetime.fromisoformat(step["completed_at"].replace("Z", "+00:00"))
                duration = int((end - start).total_seconds())

            steps.append({
                "name": step["name"],
                "status": _map_status(step["status"], step.get("conclusion")),
                "duration_s": duration,
            })

    result = {
        "id": str(run["id"]),
        "repo": run["repository"]["full_name"],
        "branch": run.get("head_branch", "unknown"),
        "commit_sha": run.get("head_sha", "")[:8],
        "status": _map_status(run["status"], run.get("conclusion")),
        "trigger": run.get("event", "unknown"),
        "started_at": run.get("run_started_at", ""),
        "finished_at": run.get("updated_at", ""),
        "steps": steps,
    }

    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def _get_build_logs(args: dict) -> list[TextContent]:
    repo = args.get("repo") or DEFAULT_REPO
    if not repo:
        return [TextContent(type="text", text='{"error": "No repo specified and GITHUB_DEFAULT_REPO not set"}')]

    run_id = _parse_build_id(args["build_id"])
    step_filter = args.get("step")

    # Download logs ZIP
    resp = await http_client.get(
        f"/repos/{repo}/actions/runs/{run_id}/logs",
        follow_redirects=True,
    )

    if resp.status_code == 404:
        return [TextContent(type="text", text="Logs not available (may have expired — GitHub retains logs for 90 days)")]

    resp.raise_for_status()

    try:
        z = zipfile.ZipFile(io.BytesIO(resp.content))
    except zipfile.BadZipFile:
        return [TextContent(type="text", text="Failed to decompress build logs")]

    if step_filter:
        for name in z.namelist():
            if step_filter.lower() in name.lower():
                content = z.read(name).decode("utf-8", errors="replace")
                return [TextContent(type="text", text=content[:10000])]
        return [TextContent(
            type="text",
            text=f"Step '{step_filter}' not found. Available: {', '.join(z.namelist())}",
        )]

    # Concatenate all log files
    all_logs = []
    for name in sorted(z.namelist()):
        content = z.read(name).decode("utf-8", errors="replace")
        all_logs.append(f"=== {name} ===\n{content}")

    combined = "\n".join(all_logs)
    if len(combined) > 10000:
        combined = combined[:10000] + "\n... (logs truncated)"

    return [TextContent(type="text", text=combined)]


async def _get_test_results(args: dict) -> list[TextContent]:
    repo = args.get("repo") or DEFAULT_REPO
    if not repo:
        return [TextContent(type="text", text='{"error": "No repo specified and GITHUB_DEFAULT_REPO not set"}')]

    run_id = _parse_build_id(args["build_id"])

    # Get check runs for this workflow run
    resp = await api_get(http_client, f"/repos/{repo}/actions/runs/{run_id}/jobs")
    jobs = resp.json().get("jobs", [])

    failures = []
    total_steps = 0
    passed_steps = 0
    failed_steps = 0

    for job in jobs:
        for step in job.get("steps", []):
            total_steps += 1
            conclusion = step.get("conclusion")
            if conclusion == "success":
                passed_steps += 1
            elif conclusion == "failure":
                failed_steps += 1
                failures.append({
                    "test_name": step["name"],
                    "file": f"job:{job['name']}",
                    "line": step.get("number", 0),
                    "error": f"Step '{step['name']}' failed in job '{job['name']}'",
                    "traceback": "",
                })

    # Try to get annotations for more detailed failure info
    for job in jobs:
        if job.get("conclusion") == "failure":
            try:
                ann_resp = await api_get(
                    http_client,
                    f"/repos/{repo}/check-runs/{job['id']}/annotations",
                )
                for ann in ann_resp.json():
                    if ann.get("annotation_level") == "failure":
                        failures.append({
                            "test_name": ann.get("title", "Unknown"),
                            "file": ann.get("path", ""),
                            "line": ann.get("start_line", 0),
                            "error": ann.get("message", ""),
                            "traceback": ann.get("raw_details", ""),
                        })
            except Exception:
                pass

    result = {
        "total": total_steps,
        "passed": passed_steps,
        "failed": failed_steps,
        "skipped": total_steps - passed_steps - failed_steps,
        "failures": failures,
    }

    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def _get_pipeline_config(args: dict) -> list[TextContent]:
    repo = args["repo"]

    # List workflow files
    try:
        resp = await api_get(http_client, f"/repos/{repo}/contents/.github/workflows")
        files = resp.json()
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return [TextContent(type="text", text="No .github/workflows directory found")]
        raise

    configs = []
    for f in files:
        if f["name"].endswith((".yml", ".yaml")):
            file_resp = await api_get(http_client, f"/repos/{repo}/contents/{f['path']}")
            file_data = file_resp.json()
            content = base64.b64decode(file_data["content"]).decode("utf-8")
            configs.append(f"# --- {f['name']} ---\n{content}")

    if not configs:
        return [TextContent(type="text", text="No workflow YAML files found")]

    combined = "\n\n".join(configs)
    if len(combined) > 5000:
        combined = combined[:5000] + "\n... (config truncated)"

    return [TextContent(type="text", text=combined)]


async def _list_recent_builds(args: dict) -> list[TextContent]:
    repo = args["repo"]
    limit = args.get("limit", 10)

    resp = await api_get(http_client, f"/repos/{repo}/actions/runs", params={
        "per_page": limit,
    })
    data = resp.json()

    builds = []
    for run in data.get("workflow_runs", []):
        builds.append({
            "id": str(run["id"]),
            "repo": run["repository"]["full_name"],
            "branch": run.get("head_branch", "unknown"),
            "commit_sha": run.get("head_sha", "")[:8],
            "status": _map_status(run["status"], run.get("conclusion")),
            "trigger": run.get("event", "unknown"),
            "started_at": run.get("run_started_at", ""),
            "finished_at": run.get("updated_at", ""),
        })

    return [TextContent(type="text", text=json.dumps(builds, indent=2))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
