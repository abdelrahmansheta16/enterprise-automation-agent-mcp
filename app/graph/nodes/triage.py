"""Triage node - classifies failure type and severity."""

from __future__ import annotations

import logging

from langchain_core.messages import AIMessage

from app.graph.utils import extract_json

logger = logging.getLogger(__name__)


async def triage_failure(state: dict, mcp_client, llm) -> dict:
    """Fetch build status and classify the failure."""
    build_id = state["build_id"]

    # Fetch build status from CI server
    build_data = await mcp_client.execute_tool(
        "get_build_status", {"build_id": build_id}
    )

    # Use LLM to classify
    prompt = f"""Analyze this CI/CD build failure and classify it.

Build data:
{build_data}

Respond in JSON format:
{{
    "severity": "low|medium|high|critical",
    "failure_category": "compilation|test|dependency|infrastructure|config",
    "summary": "brief description of the failure",
    "investigation_hints": ["hint1", "hint2"]
}}"""

    response = await llm.ainvoke(prompt)
    response_text = response.content if hasattr(response, "content") else str(response)

    # Parse LLM response
    fallback = {
        "severity": "medium",
        "failure_category": "test",
        "summary": response_text[:200] if response_text else "Unable to parse",
        "investigation_hints": [],
    }
    analysis = extract_json(response_text, fallback)

    return {
        "severity": analysis.get("severity", "medium"),
        "failure_category": analysis.get("failure_category", "test"),
        "evidence": [
            {
                "type": "build_status",
                "source": "ci/get_build_status",
                "content": build_data,
            }
        ],
        "messages": [AIMessage(content=f"Triage: {analysis.get('summary', 'Failure classified')}")],
        "current_node": "triage",
    }
