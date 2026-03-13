"""Shared HTTP utilities for MCP servers connecting to real APIs."""

import json
import logging

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception

logger = logging.getLogger(__name__)


def _is_retryable(exc: BaseException) -> bool:
    """Retry on rate limits, server errors, and transient network issues."""
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (429, 500, 502, 503, 504)
    if isinstance(exc, (httpx.ConnectError, httpx.ReadTimeout)):
        return True
    return False


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, max=10),
    retry=retry_if_exception(_is_retryable),
    reraise=True,
)
async def api_get(client: httpx.AsyncClient, path: str, **kwargs) -> httpx.Response:
    """GET request with retry on transient failures."""
    resp = await client.get(path, **kwargs)
    resp.raise_for_status()
    return resp


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, max=10),
    retry=retry_if_exception(_is_retryable),
    reraise=True,
)
async def api_post(client: httpx.AsyncClient, path: str, **kwargs) -> httpx.Response:
    """POST request with retry on transient failures."""
    resp = await client.post(path, **kwargs)
    resp.raise_for_status()
    return resp


def format_error(tool_name: str, error: Exception) -> str:
    """Format an error as a JSON string for MCP TextContent response."""
    status = None
    if isinstance(error, httpx.HTTPStatusError):
        status = error.response.status_code
    return json.dumps({
        "error": str(error),
        "tool": tool_name,
        "status_code": status,
    })
