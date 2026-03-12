import enum
import uuid

from sqlalchemy import Column, Enum as SAEnum, JSON, String, Text, Uuid

from app.models.base import Base, TimestampMixin


class WorkflowStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"
    FAILED = "failed"


class WorkflowRun(Base, TimestampMixin):
    __tablename__ = "workflow_runs"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    workflow_type = Column(String(100), nullable=False, default="cicd_investigation")
    trigger_payload = Column(JSON, nullable=False)
    status = Column(
        SAEnum(WorkflowStatus), default=WorkflowStatus.PENDING, nullable=False
    )
    current_node = Column(String(100), nullable=True)
    state_snapshot = Column(JSON, nullable=True)
    result_summary = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
