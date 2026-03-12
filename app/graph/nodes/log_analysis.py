"""Log Analysis node - fetches and analyzes CI build logs."""

from __future__ import annotations

import json
import logging

from langchain_core.messages import AIMessage

logger = logging.getLogger(__name__)


async def analyze_ci_logs(state: dict, mcp_client, llm) -> dict:
    """Fetch build logs and test results, analyze with LLM."""
    build_id = state["build_id"]

    # Fetch full build logs
    logs = await mcp_client.execute_tool(
        "get_build_logs", {"build_id": build_id}
    )

    # Fetch test results if it's a test failure
    test_results = None
    if state.get("failure_category") == "test":
        test_results = await mcp_client.execute_tool(
            "get_test_results", {"build_id": build_id}
        )

    prompt = f"""Analyze these CI/CD build logs and identify the root cause of failure.

Build logs:
{logs[:3000]}

{"Test results:" + chr(10) + str(test_results[:2000]) if test_results else "No test results available."}

Respond in JSON format:
{{
    "error_messages": ["error1", "error2"],
    "failing_tests": ["test1", "test2"],
    "stack_traces": ["trace summary"],
    "patterns": ["pattern identified"],
    "likely_cause": "brief description",
    "confidence": 0.0 to 1.0
}}"""

    response = await llm.ainvoke(prompt)
    response_text = response.content if hasattr(response, "content") else str(response)

    try:
        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            analysis = json.loads(response_text[json_start:json_end])
        else:
            analysis = {"likely_cause": response_text[:300], "confidence": 0.5}
    except json.JSONDecodeError:
        analysis = {"likely_cause": response_text[:300], "confidence": 0.5}

    evidence = [
        {
            "type": "ci_logs",
            "source": "ci/get_build_logs",
            "content": logs[:2000],
        }
    ]
    if test_results:
        evidence.append({
            "type": "test_results",
            "source": "ci/get_test_results",
            "content": test_results[:2000],
        })

    return {
        "ci_logs_analysis": analysis,
        "evidence": evidence,
        "messages": [AIMessage(content=f"Log analysis: {analysis.get('likely_cause', 'Analysis complete')}")],
        "current_node": "log_analysis",
    }
