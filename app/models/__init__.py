# Import all models so they register with Base.metadata
from app.models.base import Base  # noqa: F401
from app.models.workflow_run import WorkflowRun  # noqa: F401
from app.models.approval import ApprovalRequest  # noqa: F401
from app.models.evidence import Evidence  # noqa: F401
from app.models.report import InvestigationReport  # noqa: F401
from app.models.mcp_server import MCPServerConfig  # noqa: F401
from app.models.policy import Policy  # noqa: F401
