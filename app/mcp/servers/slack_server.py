"""Mock Slack MCP Server - simulates Slack messaging for notifications."""

import json
from datetime import datetime, timezone

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

server = Server("slack-mock")

# In-memory store for sent messages (useful for testing)
sent_messages: list[dict] = []


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="send_message",
            description="Send a message to a Slack channel",
            inputSchema={
                "type": "object",
                "properties": {
                    "channel": {"type": "string", "description": "Channel name (e.g. #incidents)"},
                    "text": {"type": "string", "description": "Message text (supports Slack markdown)"},
                },
                "required": ["channel", "text"],
            },
        ),
        Tool(
            name="create_thread",
            description="Create a new thread in a channel",
            inputSchema={
                "type": "object",
                "properties": {
                    "channel": {"type": "string", "description": "Channel name"},
                    "text": {"type": "string", "description": "Thread starter message"},
                },
                "required": ["channel", "text"],
            },
        ),
        Tool(
            name="search_messages",
            description="Search for messages in Slack",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"},
                },
                "required": ["query"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "send_message":
        msg = {
            "channel": arguments["channel"],
            "text": arguments["text"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message_id": f"msg-{len(sent_messages) + 1}",
        }
        sent_messages.append(msg)
        return [TextContent(
            type="text",
            text=json.dumps({"ok": True, "message_id": msg["message_id"], "channel": msg["channel"]}),
        )]

    elif name == "create_thread":
        thread = {
            "channel": arguments["channel"],
            "text": arguments["text"],
            "thread_ts": f"thread-{len(sent_messages) + 1}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        sent_messages.append(thread)
        return [TextContent(
            type="text",
            text=json.dumps({"ok": True, "thread_ts": thread["thread_ts"]}),
        )]

    elif name == "search_messages":
        query = arguments.get("query", "").lower()
        mock_results = [
            {
                "channel": "#incidents",
                "text": f"Previous incident related to '{query}': Database connection pool exhaustion caused cascading failures in payment service.",
                "author": "oncall-bot",
                "timestamp": "2024-01-10T15:30:00Z",
            },
            {
                "channel": "#engineering",
                "text": f"Discussion about '{query}': We should add circuit breakers to prevent retry storms.",
                "author": "alice",
                "timestamp": "2024-01-08T10:15:00Z",
            },
        ]
        return [TextContent(type="text", text=json.dumps(mock_results, indent=2))]

    return [TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
