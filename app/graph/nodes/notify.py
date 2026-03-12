"""Notify node - sends summary to Slack."""

from __future__ import annotations

import logging

from langchain_core.messages import AIMessage

logger = logging.getLogger(__name__)


async def send_notification(state: dict, mcp_client) -> dict:
    """Send investigation summary to Slack."""
    severity_emoji = {
        "low": "blue_circle",
        "medium": "yellow_circle",
        "high": "orange_circle",
        "critical": "red_circle",
    }
    emoji = severity_emoji.get(state.get("severity", "medium"), "white_circle")

    message = f""":{emoji}: *CI/CD Failure Investigation Report*

*Build:* {state.get('build_id')}
*Repository:* {state.get('repo')} ({state.get('branch')})
*Severity:* {state.get('severity', 'unknown').upper()}
*Category:* {state.get('failure_category', 'unknown')}

*Root Cause:* {state.get('root_cause', 'Under investigation')}
*Confidence:* {state.get('confidence_score', 0):.0%}

*Affected Components:* {', '.join(state.get('affected_components', ['N/A']))}

*Remediation Steps:* {len(state.get('remediation_steps', []))} steps recommended
*Approval Status:* {state.get('approval_status', 'N/A')}
*Report ID:* {state.get('report_id', 'N/A')}"""

    try:
        await mcp_client.execute_tool(
            "send_message",
            {"channel": "#incidents", "text": message},
        )
    except Exception as e:
        logger.error(f"Failed to send Slack notification: {e}")

    return {
        "messages": [AIMessage(content="Notification sent to #incidents")],
        "current_node": "notify",
    }
