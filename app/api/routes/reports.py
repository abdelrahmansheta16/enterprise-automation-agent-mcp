from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import EvidenceResponse, ReportResponse
from app.core.database import get_db
from app.models.evidence import Evidence
from app.models.report import InvestigationReport

router = APIRouter()


@router.get("/reports", response_model=list[ReportResponse])
async def list_reports(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(InvestigationReport).order_by(
            InvestigationReport.created_at.desc()
        )
    )
    return result.scalars().all()


@router.get("/reports/{report_id}", response_model=ReportResponse)
async def get_report(
    report_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(InvestigationReport).where(InvestigationReport.id == report_id)
    )
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report


@router.get("/reports/{report_id}/markdown")
async def get_report_markdown(
    report_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(InvestigationReport).where(InvestigationReport.id == report_id)
    )
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return PlainTextResponse(
        content=report.full_report_markdown or "",
        media_type="text/markdown",
    )


@router.get(
    "/workflows/{run_id}/evidence", response_model=list[EvidenceResponse]
)
async def get_workflow_evidence(
    run_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Evidence)
        .where(Evidence.workflow_run_id == run_id)
        .order_by(Evidence.created_at)
    )
    return result.scalars().all()


@router.get("/workflows/{run_id}/report", response_model=ReportResponse)
async def get_workflow_report(
    run_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(InvestigationReport).where(
            InvestigationReport.workflow_run_id == run_id
        )
    )
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(
            status_code=404, detail="Report not found for this workflow"
        )
    return report
