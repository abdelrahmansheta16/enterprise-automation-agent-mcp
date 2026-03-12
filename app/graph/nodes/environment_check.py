"""Environment Check node - inspects infrastructure, config, and past incidents."""

from __future__ import annotations

import json
import logging

from langchain_core.messages import AIMessage

logger = logging.getLogger(__name__)


async def check_environment(state: dict, mcp_client, llm) -> dict:
    """Check pipeline config, search runbooks and past incidents."""
    repo = state["repo"]
    failure_category = state.get("failure_category", "")

    # Fetch pipeline config
    pipeline_config = await mcp_client.execute_tool(
        "get_pipeline_config", {"repo": repo}
    )

    # Search relevant runbooks
    runbooks = await mcp_client.execute_tool(
        "search_runbooks", {"query": failure_category}
    )

    # Search past incidents
    incidents = await mcp_client.execute_tool(
        "search_incidents", {"query": failure_category}
    )

    prompt = f"""Analyze the environment and historical context for this CI/CD failure.

Failure context:
- Category: {failure_category}
- Severity: {state.get('severity', 'unknown')}
- CI analysis: {json.dumps(state.get('ci_logs_analysis', {}), default=str)[:500]}

Pipeline configuration:
{pipeline_config[:1500]}

Relevant runbooks found:
{runbooks[:1500]}

Past incidents:
{incidents[:1500]}

Respond in JSON format:
{{
    "config_issues": ["issue1", "issue2"],
    "relevant_runbooks": ["runbook reference"],
    "similar_incidents": ["incident reference"],
    "environmental_factors": "description of env/config factors",
    "historical_pattern": true/false
}}"""

    response = await llm.ainvoke(prompt)
    response_text = response.content if hasattr(response, "content") else str(response)

    try:
        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            analysis = json.loads(response_text[json_start:json_end])
        else:
            analysis = {"environmental_factors": response_text[:300]}
    except json.JSONDecodeError:
        analysis = {"environmental_factors": response_text[:300]}

    return {
        "environment_analysis": analysis,
        "evidence": [
            {
                "type": "pipeline_config",
                "source": "ci/get_pipeline_config",
                "content": pipeline_config[:1500],
            },
            {
                "type": "runbooks",
                "source": "wiki/search_runbooks",
                "content": runbooks[:1500],
            },
            {
                "type": "past_incidents",
                "source": "wiki/search_incidents",
                "content": incidents[:1500],
            },
        ],
        "messages": [AIMessage(content=f"Environment check: {analysis.get('environmental_factors', 'Check complete')[:200]}")],
        "current_node": "environment_check",
    }
