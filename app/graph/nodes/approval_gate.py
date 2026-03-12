"""Approval Gate node - creates approval request and pauses workflow."""

from __future__ import annotations

import logging
import uuid

from langchain_core.messages import AIMessage

logger = logging.getLogger(__name__)


async def request_approval(state: dict, db_session=None) -> dict:
    """Create an approval request. The graph will be interrupted before this node."""
    # If we already have an approval decision (graph was resumed), just pass through
    if state.get("approval_status") in ("approved", "rejected"):
        return {
            "messages": [AIMessage(content=f"Approval decision: {state['approval_status']}")],
            "current_node": "approval_gate",
        }

    # Create approval request in database
    approval_id = str(uuid.uuid4())

    if db_session:
        from app.models.approval import ApprovalRequest
        from app.models.workflow_run import WorkflowRun, WorkflowStatus

        approval = ApprovalRequest(
            id=uuid.UUID(approval_id),
            workflow_run_id=uuid.UUID(state["workflow_run_id"]),
            action_description=f"Execute remediation for: {state.get('root_cause', 'unknown issue')}",
            risk_level=state.get("severity", "medium"),
            policy_evaluation={"requires_approval": True, "severity": state.get("severity")},
        )
        db_session.add(approval)

        # Update workflow status
        from sqlalchemy import select

        result = await db_session.execute(
            select(WorkflowRun).where(
                WorkflowRun.id == uuid.UUID(state["workflow_run_id"])
            )
        )
        run = result.scalar_one_or_none()
        if run:
            run.status = WorkflowStatus.AWAITING_APPROVAL
            run.current_node = "approval_gate"
        await db_session.commit()

    return {
        "approval_status": "pending",
        "approval_id": approval_id,
        "messages": [AIMessage(content=f"Approval requested (ID: {approval_id}). Waiting for human review.")],
        "current_node": "approval_gate",
    }
