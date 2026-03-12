"""Mock GitHub MCP Server - simulates GitHub API for CI/CD investigation."""

import json
from datetime import datetime, timedelta, timezone

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

server = Server("github-mock")

MOCK_COMMITS = [
    {
        "sha": "a1b2c3d4",
        "message": "feat: add retry logic to payment service",
        "author": "alice@example.com",
        "date": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
        "files_changed": [
            "src/services/payment.py",
            "src/utils/retry.py",
            "tests/test_payment.py",
        ],
    },
    {
        "sha": "e5f6g7h8",
        "message": "fix: update database connection pool settings",
        "author": "bob@example.com",
        "date": (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat(),
        "files_changed": ["src/config/database.py", "docker-compose.yml"],
    },
    {
        "sha": "i9j0k1l2",
        "message": "chore: bump numpy from 1.24 to 1.26",
        "author": "dependabot@github.com",
        "date": (datetime.now(timezone.utc) - timedelta(hours=8)).isoformat(),
        "files_changed": ["requirements.txt", "requirements-lock.txt"],
    },
    {
        "sha": "m3n4o5p6",
        "message": "refactor: extract validation logic into separate module",
        "author": "charlie@example.com",
        "date": (datetime.now(timezone.utc) - timedelta(hours=12)).isoformat(),
        "files_changed": [
            "src/api/validators.py",
            "src/api/routes.py",
            "src/models/schemas.py",
        ],
    },
]

MOCK_DIFFS = {
    "a1b2c3d4": """diff --git a/src/services/payment.py b/src/services/payment.py
index 1234567..abcdefg 100644
--- a/src/services/payment.py
+++ b/src/services/payment.py
@@ -45,6 +45,15 @@ class PaymentService:
-    def process_payment(self, amount: float, currency: str):
-        response = self.gateway.charge(amount, currency)
-        return response
+    @retry(max_attempts=3, backoff=2.0)
+    def process_payment(self, amount: float, currency: str):
+        try:
+            response = self.gateway.charge(amount, currency)
+            if response.status_code != 200:
+                raise PaymentError(f"Gateway returned {response.status_code}")
+            return response
+        except ConnectionError as e:
+            logger.warning(f"Payment gateway connection failed: {e}")
+            raise
""",
    "e5f6g7h8": """diff --git a/src/config/database.py b/src/config/database.py
index 1234567..abcdefg 100644
--- a/src/config/database.py
+++ b/src/config/database.py
@@ -10,3 +10,3 @@ DATABASE_CONFIG = {
-    "pool_size": 5,
+    "pool_size": 20,
-    "max_overflow": 10,
+    "max_overflow": 40,
+    "pool_timeout": 30,
+    "pool_recycle": 1800,
""",
    "i9j0k1l2": """diff --git a/requirements.txt b/requirements.txt
--- a/requirements.txt
+++ b/requirements.txt
@@ -5,1 +5,1 @@
-numpy==1.24.0
+numpy==1.26.0
""",
}

MOCK_PRS = [
    {
        "number": 142,
        "title": "Add retry logic to payment service",
        "author": "alice",
        "state": "merged",
        "merged_at": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
        "head_sha": "a1b2c3d4",
    },
    {
        "number": 141,
        "title": "Update database pool settings for production load",
        "author": "bob",
        "state": "merged",
        "merged_at": (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat(),
        "head_sha": "e5f6g7h8",
    },
    {
        "number": 140,
        "title": "Bump numpy from 1.24 to 1.26",
        "author": "dependabot",
        "state": "merged",
        "merged_at": (datetime.now(timezone.utc) - timedelta(hours=8)).isoformat(),
        "head_sha": "i9j0k1l2",
    },
]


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
                    "state": {"type": "string", "description": "PR state filter", "default": "merged"},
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
    if name == "get_recent_commits":
        limit = arguments.get("limit", 10)
        commits = MOCK_COMMITS[:limit]
        return [TextContent(type="text", text=json.dumps(commits, indent=2))]

    elif name == "get_commit_diff":
        sha = arguments.get("commit_sha", "")
        diff = MOCK_DIFFS.get(sha, f"No diff found for commit {sha}")
        return [TextContent(type="text", text=diff)]

    elif name == "get_pull_requests":
        return [TextContent(type="text", text=json.dumps(MOCK_PRS, indent=2))]

    elif name == "search_code":
        query = arguments.get("query", "")
        results = [
            {
                "file": "src/services/payment.py",
                "line": 47,
                "content": f"# Matches query: {query}",
            }
        ]
        return [TextContent(type="text", text=json.dumps(results, indent=2))]

    return [TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
