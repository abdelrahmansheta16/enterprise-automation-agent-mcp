from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import ApprovalDecisionRequest, ApprovalResponse
from app.core.database import get_db
from app.models.approval import ApprovalRequest, ApprovalStatus

router = APIRouter()


@router.get("/approvals", response_model=list[ApprovalResponse])
async def list_approvals(
    status: str = "pending",
    db: AsyncSession = Depends(get_db),
):
    query = select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc())
    if status:
        query = query.where(ApprovalRequest.status == status)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/approvals/{approval_id}", response_model=ApprovalResponse)
async def get_approval(
    approval_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ApprovalRequest).where(ApprovalRequest.id == approval_id)
    )
    approval = result.scalar_one_or_none()
    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")
    return approval


@router.post("/approvals/{approval_id}/decide", response_model=ApprovalResponse)
async def decide_approval(
    approval_id: UUID,
    request: ApprovalDecisionRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ApprovalRequest).where(ApprovalRequest.id == approval_id)
    )
    approval = result.scalar_one_or_none()
    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")

    if approval.status != ApprovalStatus.PENDING:
        raise HTTPException(
            status_code=400, detail="Approval already decided"
        )

    if request.decision not in ("approved", "rejected"):
        raise HTTPException(
            status_code=400, detail="Decision must be 'approved' or 'rejected'"
        )

    approval.status = ApprovalStatus(request.decision)
    approval.reviewer_notes = request.reviewer_notes
    await db.commit()
    await db.refresh(approval)
    return approval
