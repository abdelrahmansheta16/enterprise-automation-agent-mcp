"""Remediation node - suggests fixes and determines if approval is needed."""

from __future__ import annotations

import json
import logging

from langchain_core.messages import AIMessage

logger = logging.getLogger(__name__)


async def suggest_remediation(state: dict, mcp_client, llm, policy_engine=None) -> dict:
    """Generate remediation steps and check policy for approval requirement."""
    # Search for relevant runbooks
    runbooks = await mcp_client.execute_tool(
        "search_runbooks", {"query": state.get("root_cause", "failure")}
    )

    prompt = f"""Based on the root cause analysis, suggest remediation steps.

Root cause: {state.get('root_cause', 'Unknown')}
Confidence: {state.get('confidence_score', 0)}
Severity: {state.get('severity', 'unknown')}
Affected components: {state.get('affected_components', [])}

Relevant runbooks:
{runbooks[:1500]}

Respond in JSON format:
{{
    "remediation_steps": [
        {{
            "step": 1,
            "action": "description of action",
            "risk_level": "low|medium|high",
            "automated": true/false,
            "involves_production": true/false
        }}
    ],
    "immediate_actions": ["action1", "action2"],
    "long_term_fixes": ["fix1", "fix2"]
}}"""

    response = await llm.ainvoke(prompt)
    response_text = response.content if hasattr(response, "content") else str(response)

    try:
        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            analysis = json.loads(response_text[json_start:json_end])
        else:
            analysis = {"remediation_steps": []}
    except json.JSONDecodeError:
        analysis = {"remediation_steps": []}

    steps = analysis.get("remediation_steps", [])

    # Determine if approval is required via policy engine or severity heuristic
    requires_approval = False
    if policy_engine:
        context = {
            "severity": state.get("severity", "medium"),
            "failure_category": state.get("failure_category", ""),
            "remediation": {
                "involves_production": any(
                    s.get("involves_production", False) for s in steps
                ),
                "has_high_risk_steps": any(
                    s.get("risk_level") in ("high", "critical") for s in steps
                ),
            },
        }
        try:
            decision = await policy_engine.evaluate(context)
            requires_approval = decision.action == "require_approval"
        except Exception as e:
            logger.warning(f"Policy evaluation failed, defaulting to require approval: {e}")
            requires_approval = True
    else:
        # Fallback heuristic
        requires_approval = state.get("severity") in ("high", "critical")

    return {
        "remediation_steps": steps,
        "requires_approval": requires_approval,
        "evidence": [
            {
                "type": "remediation_runbooks",
                "source": "wiki/search_runbooks",
                "content": runbooks[:1000],
            }
        ],
        "messages": [AIMessage(content=f"Remediation: {len(steps)} steps suggested. Approval required: {requires_approval}")],
        "current_node": "remediation",
    }
