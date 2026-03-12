import uuid

from sqlalchemy import Boolean, Column, Integer, JSON, String, Text, Uuid

from app.models.base import Base, TimestampMixin


class Policy(Base, TimestampMixin):
    __tablename__ = "policies"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    name = Column(String(200), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    priority = Column(Integer, default=100, nullable=False)
    conditions = Column(JSON, nullable=False)
    action = Column(String(50), nullable=False)
    scope = Column(JSON, nullable=True)
