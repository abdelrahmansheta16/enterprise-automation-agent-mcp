"""Slack MCP Server - connects to real Slack Web API."""

import asyncio
import json
import logging
import os

import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

logger = logging.getLogger(__name__)

SLACK_BOT_TOKEN = os.environ.get("SLACK_BOT_TOKEN", "")
SLACK_USER_TOKEN = os.environ.get("SLACK_USER_TOKEN", "")

if not SLACK_BOT_TOKEN:
    logger.warning("SLACK_BOT_TOKEN not set — Slack API calls will fail")

http_client = httpx.AsyncClient(
    base_url="https://slack.com/api",
    headers={
        "Authorization": f"Bearer {SLACK_BOT_TOKEN}",
        "Content-Type": "application/json; charset=utf-8",
    },
    timeout=10.0,
)

server = Server("slack")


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
    try:
        if name == "send_message":
            return await _send_message(arguments)
        elif name == "create_thread":
            return await _create_thread(arguments)
        elif name == "search_messages":
            return await _search_messages(arguments)
        return [TextContent(type="text", text=f"Unknown tool: {name}")]
    except Exception as e:
        logger.error("Tool %s failed: %s", name, e)
        return [TextContent(type="text", text=json.dumps({"error": str(e), "tool": name}))]


async def _send_message(args: dict) -> list[TextContent]:
    channel = args["channel"]
    text = args["text"]

    resp = await http_client.post("chat.postMessage", json={
        "channel": channel,
        "text": text,
    })
    data = resp.json()

    if not data.get("ok"):
        return [TextContent(type="text", text=json.dumps({
            "ok": False,
            "error": data.get("error", "Unknown Slack error"),
        }))]

    return [TextContent(type="text", text=json.dumps({
        "ok": True,
        "message_id": data.get("ts", ""),
        "channel": data.get("channel", channel),
    }))]


async def _create_thread(args: dict) -> list[TextContent]:
    channel = args["channel"]
    text = args["text"]

    resp = await http_client.post("chat.postMessage", json={
        "channel": channel,
        "text": text,
    })
    data = resp.json()

    if not data.get("ok"):
        return [TextContent(type="text", text=json.dumps({
            "ok": False,
            "error": data.get("error", "Unknown Slack error"),
        }))]

    return [TextContent(type="text", text=json.dumps({
        "ok": True,
        "thread_ts": data.get("ts", ""),
    }))]


async def _search_messages(args: dict) -> list[TextContent]:
    query = args["query"]

    # search.messages requires a user token, not a bot token
    token = SLACK_USER_TOKEN or SLACK_BOT_TOKEN
    if not token:
        return [TextContent(type="text", text=json.dumps([]))]

    search_client = httpx.AsyncClient(
        base_url="https://slack.com/api",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        timeout=10.0,
    )

    try:
        resp = await search_client.post("search.messages", data={
            "query": query,
            "count": 10,
        })
        data = resp.json()

        if not data.get("ok"):
            logger.warning("Slack search failed: %s", data.get("error"))
            return [TextContent(type="text", text=json.dumps([]))]

        messages = data.get("messages", {}).get("matches", [])
        results = []
        for msg in messages[:10]:
            results.append({
                "channel": msg.get("channel", {}).get("name", "unknown"),
                "text": msg.get("text", "")[:500],
                "author": msg.get("username", msg.get("user", "unknown")),
                "timestamp": msg.get("ts", ""),
            })

        return [TextContent(type="text", text=json.dumps(results, indent=2))]
    finally:
        await search_client.aclose()


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
