import asyncio
import logging
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    WorkflowListResponse,
    WorkflowRunResponse,
    WorkflowTriggerRequest,
)
from app.core.database import async_session_factory, get_db
from app.graph.builder import compile_investigation_graph
from app.models.approval import ApprovalRequest, ApprovalStatus
from app.models.workflow_run import WorkflowRun, WorkflowStatus

logger = logging.getLogger(__name__)
router = APIRouter()


async def _execute_workflow_graph(
    run_id: UUID,
    trigger_payload: dict[str, Any],
    mcp_client: Any,
    llm: Any,
    policy_engine: Any,
    checkpointer: Any,
) -> None:
    """Execute the LangGraph investigation workflow in the background."""
    async with async_session_factory() as db_session:
        try:
            # Update status to RUNNING
            result = await db_session.execute(
                select(WorkflowRun).where(WorkflowRun.id == run_id)
            )
            run = result.scalar_one()
            run.status = WorkflowStatus.RUNNING
            run.current_node = "triage"
            await db_session.commit()

            # Compile graph with this session
            compiled_graph = compile_investigation_graph(
                mcp_client=mcp_client,
                llm=llm,
                db_session=db_session,
                policy_engine=policy_engine,
                checkpointer=checkpointer,
            )

            # Build initial state from trigger_payload
            initial_state = {
                "repo": trigger_payload.get("repo", ""),
                "branch": trigger_payload.get("branch", "main"),
                "build_id": trigger_payload.get("build_id", ""),
                "failure_type": trigger_payload.get("failure_type", ""),
                "workflow_run_id": str(run_id),
                "messages": [],
                "evidence": [],
                "affected_components": [],
                "remediation_steps": [],
                "requires_approval": False,
                "confidence_score": 0.0,
                "report_generated": False,
                "retry_count": 0,
                "current_node": "",
            }

            config = {"configurable": {"thread_id": str(run_id)}}
            final_state = await compiled_graph.ainvoke(initial_state, config=config)

            # Refresh the run to get latest state
            await db_session.refresh(run)

            # Check if graph was interrupted before approval_gate
            if final_state.get("requires_approval") and not final_state.get(
                "approval_status"
            ):
                run.status = WorkflowStatus.AWAITING_APPROVAL
                run.current_node = "approval_gate"
                approval = ApprovalRequest(
                    workflow_run_id=run.id,
                    action_description=(
                        f"Execute remediation for: "
                        f"{final_state.get('root_cause', 'unknown')}"
                    ),
                    risk_level=final_state.get("severity", "medium"),
                    policy_evaluation={
                        "requires_approval": True,
                        "severity": final_state.get("severity"),
                    },
                )
                db_session.add(approval)
            else:
                run.status = WorkflowStatus.COMPLETED
                run.result_summary = final_state.get(
                    "root_cause", "Investigation complete"
                )
                run.current_node = final_state.get("current_node", "")

            await db_session.commit()
            logger.info("Workflow %s finished with status %s", run_id, run.status)

        except Exception as e:
            logger.exception("Workflow %s failed: %s", run_id, e)
            try:
                await db_session.rollback()
                result = await db_session.execute(
                    select(WorkflowRun).where(WorkflowRun.id == run_id)
                )
                run = result.scalar_one_or_none()
                if run:
                    run.status = WorkflowStatus.FAILED
                    run.error_message = str(e)[:2000]
                    await db_session.commit()
            except Exception as inner_e:
                logger.error(
                    "Failed to update workflow %s status: %s", run_id, inner_e
                )


async def _resume_workflow_graph(
    run_id: UUID,
    approval_status: str,
    mcp_client: Any,
    llm: Any,
    policy_engine: Any,
    checkpointer: Any,
) -> None:
    """Resume the investigation graph after an approval decision."""
    async with async_session_factory() as db_session:
        try:
            compiled_graph = compile_investigation_graph(
                mcp_client=mcp_client,
                llm=llm,
                db_session=db_session,
                policy_engine=policy_engine,
                checkpointer=checkpointer,
            )

            config = {"configurable": {"thread_id": str(run_id)}}

            # Inject approval decision into checkpoint state
            await compiled_graph.aupdate_state(
                config,
                {"approval_status": approval_status, "approval_id": str(run_id)},
            )

            # Resume execution from the interrupt point
            final_state = await compiled_graph.ainvoke(None, config=config)

            # Update DB
            result = await db_session.execute(
                select(WorkflowRun).where(WorkflowRun.id == run_id)
            )
            run = result.scalar_one_or_none()
            if run:
                run.status = WorkflowStatus.COMPLETED
                run.result_summary = final_state.get(
                    "root_cause", "Investigation complete"
                )
                run.current_node = final_state.get("current_node", "")
                await db_session.commit()
                logger.info("Workflow %s resumed and completed", run_id)

        except Exception as e:
            logger.exception("Workflow resume %s failed: %s", run_id, e)
            try:
                await db_session.rollback()
                result = await db_session.execute(
                    select(WorkflowRun).where(WorkflowRun.id == run_id)
                )
                run = result.scalar_one_or_none()
                if run:
                    run.status = WorkflowStatus.FAILED
                    run.error_message = str(e)[:2000]
                    await db_session.commit()
            except Exception:
                pass


@router.post("/workflows", response_model=WorkflowRunResponse, status_code=201)
async def trigger_workflow(
    request: WorkflowTriggerRequest,
    req: Request,
    db: AsyncSession = Depends(get_db),
):
    run = WorkflowRun(
        workflow_type=request.workflow_type,
        trigger_payload=request.trigger_payload,
        status=WorkflowStatus.PENDING,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    # Kick off the graph in the background
    asyncio.create_task(
        _execute_workflow_graph(
            run_id=run.id,
            trigger_payload=request.trigger_payload,
            mcp_client=req.app.state.mcp_client,
            llm=req.app.state.llm,
            policy_engine=req.app.state.policy_engine,
            checkpointer=req.app.state.checkpointer,
        )
    )

    return run


@router.get("/workflows", response_model=WorkflowListResponse)
async def list_workflows(
    status: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    query = select(WorkflowRun).order_by(WorkflowRun.created_at.desc())
    if status:
        query = query.where(WorkflowRun.status == status)
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    runs = result.scalars().all()

    count_query = select(WorkflowRun)
    if status:
        count_query = count_query.where(WorkflowRun.status == status)
    count_result = await db.execute(count_query)
    total = len(count_result.scalars().all())

    return WorkflowListResponse(total=total, runs=runs)


@router.get("/workflows/{run_id}", response_model=WorkflowRunResponse)
async def get_workflow(
    run_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    return run


@router.post("/workflows/{run_id}/resume", response_model=WorkflowRunResponse)
async def resume_workflow(
    run_id: UUID,
    req: Request,
    db: AsyncSession = Depends(get_db),
):
    """Resume a workflow that is waiting for approval."""
    result = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Workflow run not found")

    if run.status != WorkflowStatus.AWAITING_APPROVAL:
        raise HTTPException(
            status_code=400,
            detail=f"Workflow is in '{run.status}' state, not 'awaiting_approval'",
        )

    # Check the approval decision
    approval_result = await db.execute(
        select(ApprovalRequest)
        .where(ApprovalRequest.workflow_run_id == run_id)
        .order_by(ApprovalRequest.created_at.desc())
    )
    approval = approval_result.scalar_one_or_none()

    if not approval or approval.status == ApprovalStatus.PENDING:
        raise HTTPException(
            status_code=400,
            detail="No approval decision has been made yet",
        )

    # Update status and resume graph in background
    approval_decision = (
        "approved" if approval.status == ApprovalStatus.APPROVED else "rejected"
    )
    run.status = WorkflowStatus.RUNNING
    await db.commit()
    await db.refresh(run)

    asyncio.create_task(
        _resume_workflow_graph(
            run_id=run.id,
            approval_status=approval_decision,
            mcp_client=req.app.state.mcp_client,
            llm=req.app.state.llm,
            policy_engine=req.app.state.policy_engine,
            checkpointer=req.app.state.checkpointer,
        )
    )

    return run
