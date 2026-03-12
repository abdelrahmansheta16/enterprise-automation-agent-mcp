import uuid

from sqlalchemy import Column, Float, ForeignKey, JSON, String, Text, Uuid

from app.models.base import Base, TimestampMixin


class InvestigationReport(Base, TimestampMixin):
    __tablename__ = "investigation_reports"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    workflow_run_id = Column(
        Uuid,
        ForeignKey("workflow_runs.id"),
        nullable=False,
        unique=True,
    )
    title = Column(String(500), nullable=False)
    root_cause = Column(Text, nullable=False)
    confidence_score = Column(Float, nullable=False)
    affected_components = Column(JSON, nullable=True)
    remediation_steps = Column(JSON, nullable=True)
    evidence_summary = Column(JSON, nullable=True)
    full_report_markdown = Column(Text, nullable=True)
