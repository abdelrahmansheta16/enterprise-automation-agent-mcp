import enum
import uuid

from sqlalchemy import Column, Enum as SAEnum, ForeignKey, JSON, String, Text, Uuid

from app.models.base import Base, TimestampMixin


class ApprovalStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ApprovalRequest(Base, TimestampMixin):
    __tablename__ = "approval_requests"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    workflow_run_id = Column(
        Uuid, ForeignKey("workflow_runs.id"), nullable=False
    )
    action_description = Column(Text, nullable=False)
    risk_level = Column(String(20), nullable=False)
    policy_evaluation = Column(JSON, nullable=True)
    status = Column(
        SAEnum(ApprovalStatus), default=ApprovalStatus.PENDING, nullable=False
    )
    reviewer_notes = Column(Text, nullable=True)
