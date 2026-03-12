import uuid

from sqlalchemy import Column, ForeignKey, JSON, String, Text, Uuid

from app.models.base import Base, TimestampMixin


class Evidence(Base, TimestampMixin):
    __tablename__ = "evidence"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    workflow_run_id = Column(
        Uuid, ForeignKey("workflow_runs.id"), nullable=False
    )
    evidence_type = Column(String(50), nullable=False)
    source = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    metadata_ = Column("metadata", JSON, nullable=True)
