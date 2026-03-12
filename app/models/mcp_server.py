import uuid

from sqlalchemy import Boolean, Column, JSON, String, Uuid

from app.models.base import Base, TimestampMixin


class MCPServerConfig(Base, TimestampMixin):
    __tablename__ = "mcp_servers"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    name = Column(String(100), unique=True, nullable=False)
    transport_type = Column(String(20), nullable=False, default="stdio")
    command = Column(String(500), nullable=True)
    url = Column(String(500), nullable=True)
    args = Column(JSON, nullable=True)
    env_vars = Column(JSON, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    capabilities = Column(JSON, nullable=True)
