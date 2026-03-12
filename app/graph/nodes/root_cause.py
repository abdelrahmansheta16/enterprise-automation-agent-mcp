"""Root Cause node - synthesizes all analyses into a root cause determination."""

from __future__ import annotations

import json
import logging

from langchain_core.messages import AIMessage

logger = logging.getLogger(__name__)


async def synthesize_root_cause(state: dict, llm) -> dict:
    """Synthesize all analysis results into a root cause determination."""
    prompt = f"""Based on all the investigation evidence, determine the most likely root cause.

CI Log Analysis:
{json.dumps(state.get('ci_logs_analysis', {}), default=str)[:1500]}

Code Review Analysis:
{json.dumps(state.get('code_review_analysis', {}), default=str)[:1500]}

Environment Analysis:
{json.dumps(state.get('environment_analysis', {}), default=str)[:1500]}

Failure context:
- Repository: {state.get('repo')}
- Branch: {state.get('branch')}
- Build: {state.get('build_id')}
- Category: {state.get('failure_category')}
- Severity: {state.get('severity')}

Respond in JSON format:
{{
    "root_cause": "Clear description of the root cause",
    "confidence_score": 0.0 to 1.0,
    "contributing_factors": ["factor1", "factor2"],
    "affected_components": ["component1", "component2"],
    "evidence_strength": "strong|moderate|weak"
}}"""

    response = await llm.ainvoke(prompt)
    response_text = response.content if hasattr(response, "content") else str(response)

    try:
        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            analysis = json.loads(response_text[json_start:json_end])
        else:
            analysis = {
                "root_cause": response_text[:500],
                "confidence_score": 0.5,
                "affected_components": [],
            }
    except json.JSONDecodeError:
        analysis = {
            "root_cause": response_text[:500],
            "confidence_score": 0.5,
            "affected_components": [],
        }

    return {
        "root_cause": analysis.get("root_cause", "Undetermined"),
        "confidence_score": analysis.get("confidence_score", 0.5),
        "affected_components": analysis.get("affected_components", []),
        "messages": [AIMessage(content=f"Root cause: {analysis.get('root_cause', '')[:200]}")],
        "current_node": "root_cause",
    }
