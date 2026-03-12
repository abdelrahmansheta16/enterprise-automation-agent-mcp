"""Report Generator node - creates structured investigation report."""

from __future__ import annotations

import json
import logging
import uuid

from langchain_core.messages import AIMessage

logger = logging.getLogger(__name__)


async def generate_report(state: dict, llm, db_session=None) -> dict:
    """Compile all evidence and generate structured report."""
    evidence_summary = []
    for ev in state.get("evidence", []):
        evidence_summary.append({
            "type": ev.get("type"),
            "source": ev.get("source"),
            "preview": ev.get("content", "")[:200],
        })

    prompt = f"""Generate a structured investigation report based on this analysis.

Repository: {state.get('repo')}
Branch: {state.get('branch')}
Build: {state.get('build_id')}
Severity: {state.get('severity')}
Failure Category: {state.get('failure_category')}

Root Cause: {state.get('root_cause')}
Confidence: {state.get('confidence_score')}
Affected Components: {state.get('affected_components', [])}

CI Log Analysis: {json.dumps(state.get('ci_logs_analysis', {}), default=str)[:800]}
Code Review: {json.dumps(state.get('code_review_analysis', {}), default=str)[:800]}
Environment: {json.dumps(state.get('environment_analysis', {}), default=str)[:800]}

Remediation Steps: {json.dumps(state.get('remediation_steps', []), default=str)[:800]}
Approval Status: {state.get('approval_status', 'N/A')}

Write a clear, professional Markdown report with these sections:
1. Executive Summary
2. Timeline of Events
3. Root Cause Analysis
4. Evidence Summary
5. Remediation Steps
6. Confidence Assessment
7. Recommendations"""

    response = await llm.ainvoke(prompt)
    report_markdown = response.content if hasattr(response, "content") else str(response)

    report_id = str(uuid.uuid4())

    # Store report in database
    if db_session:
        from app.models.report import InvestigationReport

        report = InvestigationReport(
            id=uuid.UUID(report_id),
            workflow_run_id=uuid.UUID(state["workflow_run_id"]),
            title=f"CI/CD Failure Investigation: {state.get('build_id')}",
            root_cause=state.get("root_cause", "Undetermined"),
            confidence_score=state.get("confidence_score", 0.0),
            affected_components=state.get("affected_components", []),
            remediation_steps=state.get("remediation_steps", []),
            evidence_summary=evidence_summary,
            full_report_markdown=report_markdown,
        )
        db_session.add(report)
        await db_session.commit()

    return {
        "report_generated": True,
        "report_id": report_id,
        "messages": [AIMessage(content=f"Report generated (ID: {report_id})")],
        "current_node": "report_generator",
    }
