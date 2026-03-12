"""Mock Wiki/Knowledge Base MCP Server - simulates internal runbooks and incident history."""

import json

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

server = Server("wiki-mock")

RUNBOOKS = {
    "rb-001": {
        "id": "rb-001",
        "title": "Payment Service Failure Recovery",
        "tags": ["payment", "gateway", "retry"],
        "content": """# Payment Service Failure Recovery

## Symptoms
- Payment processing failures
- Connection timeouts to payment gateway
- Retry storms causing cascading failures

## Diagnosis Steps
1. Check payment gateway status page
2. Review connection pool metrics in Grafana
3. Check recent deployments for configuration changes
4. Review error logs for pattern (ConnectionError vs TimeoutError)

## Recovery Steps
1. If gateway is down: Enable circuit breaker, notify customers
2. If connection pool exhausted: Scale pool size, check for connection leaks
3. If retry storm: Disable retries temporarily, add exponential backoff
4. If deployment issue: Rollback to last known good version

## Escalation
- P1: Page payment-team-oncall
- P2: Slack #payment-incidents
""",
    },
    "rb-002": {
        "id": "rb-002",
        "title": "Database Connection Pool Troubleshooting",
        "tags": ["database", "connection-pool", "performance"],
        "content": """# Database Connection Pool Troubleshooting

## Symptoms
- Slow queries
- Connection timeout errors
- "too many connections" errors

## Diagnosis
1. Check current pool utilization: SELECT count(*) FROM pg_stat_activity
2. Review pool_size and max_overflow settings
3. Check for long-running queries
4. Review recent config changes

## Recovery
1. Kill long-running queries if safe
2. Increase pool_size if under-provisioned
3. Add connection recycling (pool_recycle)
4. Restart application if pool is corrupted
""",
    },
    "rb-003": {
        "id": "rb-003",
        "title": "CI/CD Pipeline Failure Triage",
        "tags": ["ci", "pipeline", "testing"],
        "content": """# CI/CD Pipeline Failure Triage

## Common Failure Categories
1. **Test failures**: Check test logs, review recent code changes
2. **Dependency failures**: Check package registry, review requirements changes
3. **Infrastructure failures**: Check runner status, review resource limits
4. **Configuration failures**: Check env vars, review pipeline config changes

## Triage Process
1. Identify which step failed
2. Check if failure is flaky (re-run if suspected)
3. Review the commit that triggered the build
4. Check if similar failures occurred recently
5. Assign to appropriate team based on failure category
""",
    },
}

PAST_INCIDENTS = [
    {
        "id": "inc-2024-001",
        "title": "Payment gateway connection exhaustion",
        "severity": "high",
        "date": "2024-01-10",
        "root_cause": "Connection pool size was too small for peak traffic. Retry logic without backoff caused connection storm.",
        "resolution": "Increased pool size from 5 to 20, added exponential backoff to retry logic.",
        "affected_services": ["payment-service", "checkout-service"],
    },
    {
        "id": "inc-2024-002",
        "title": "Test suite regression after numpy upgrade",
        "severity": "medium",
        "date": "2024-01-05",
        "root_cause": "numpy 1.26 changed default dtype behavior, breaking numerical comparison tests.",
        "resolution": "Updated tests to use explicit dtypes and approximate comparisons.",
        "affected_services": ["ml-pipeline", "analytics-service"],
    },
    {
        "id": "inc-2024-003",
        "title": "CI runner out of disk space",
        "severity": "low",
        "date": "2023-12-28",
        "root_cause": "Docker image cache filled up disk on CI runners.",
        "resolution": "Added weekly cache cleanup job, increased runner disk size.",
        "affected_services": ["ci-infrastructure"],
    },
]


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
                    "id": {"type": "string", "description": "Runbook ID (e.g. rb-001)"},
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
    if name == "search_runbooks":
        query = arguments.get("query", "").lower()
        results = []
        for rb in RUNBOOKS.values():
            if (
                query in rb["title"].lower()
                or any(query in tag for tag in rb["tags"])
                or query in rb["content"].lower()
            ):
                results.append({"id": rb["id"], "title": rb["title"], "tags": rb["tags"]})
        return [TextContent(type="text", text=json.dumps(results, indent=2))]

    elif name == "get_runbook":
        rb_id = arguments.get("id", "")
        runbook = RUNBOOKS.get(rb_id)
        if not runbook:
            return [TextContent(type="text", text=f"Runbook {rb_id} not found")]
        return [TextContent(type="text", text=json.dumps(runbook, indent=2))]

    elif name == "search_incidents":
        query = arguments.get("query", "").lower()
        results = []
        for inc in PAST_INCIDENTS:
            if (
                query in inc["title"].lower()
                or query in inc["root_cause"].lower()
                or any(query in svc for svc in inc["affected_services"])
            ):
                results.append(inc)
        return [TextContent(type="text", text=json.dumps(results, indent=2))]

    return [TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
