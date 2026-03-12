import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy import func, select

from app.api.schemas import HealthResponse, ModelInfoResponse
from app.core.config import config
from app.core.database import async_session_factory, init_db
from app.mcp.client import MCPClientManager
from app.models.policy import Policy
from app.policy.engine import PolicyEngine
from app.policy.rules import DEFAULT_POLICIES

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: initialize database
    await init_db()

    # Seed default policies if table is empty
    async with async_session_factory() as session:
        count_result = await session.execute(
            select(func.count()).select_from(Policy)
        )
        count = count_result.scalar()
        if count == 0:
            for policy_data in DEFAULT_POLICIES:
                session.add(Policy(**policy_data))
            await session.commit()
            logger.info("Seeded %d default policies", len(DEFAULT_POLICIES))

    # Initialize MCP client and connect to default servers
    mcp_client = MCPClientManager()
    try:
        results = await mcp_client.connect_defaults()
        logger.info("MCP servers connected: %s", list(results.keys()))
    except Exception as e:
        logger.warning("MCP default server connection failed (non-fatal): %s", e)
    app.state.mcp_client = mcp_client

    # Create LLM instance (lazy - only used if API key is set)
    llm = None
    if config.anthropic_api_key:
        from langchain_anthropic import ChatAnthropic

        llm = ChatAnthropic(
            model=config.llm_model,
            anthropic_api_key=config.anthropic_api_key,
        )
    app.state.llm = llm

    # Policy engine and checkpointer
    app.state.policy_engine = PolicyEngine()
    app.state.checkpointer = MemorySaver()

    logger.info("Application startup complete")
    yield

    # Shutdown: disconnect MCP servers
    await mcp_client.disconnect_all()
    logger.info("MCP servers disconnected")


app = FastAPI(
    title="Enterprise Automation Agent",
    description="MCP-powered enterprise automation with LangGraph orchestration",
    version=config.api_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=(
        config.cors_origins.split(",") if config.cors_origins != "*" else ["*"]
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from app.api.routes import approvals, mcp_servers, policies, reports, workflows

app.include_router(workflows.router, prefix="/api/v1", tags=["workflows"])
app.include_router(approvals.router, prefix="/api/v1", tags=["approvals"])
app.include_router(mcp_servers.router, prefix="/api/v1", tags=["mcp-servers"])
app.include_router(reports.router, prefix="/api/v1", tags=["reports"])
app.include_router(policies.router, prefix="/api/v1", tags=["policies"])


@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse()


@app.get("/model-info", response_model=ModelInfoResponse)
async def model_info(request: Request):
    mcp_client = getattr(request.app.state, "mcp_client", None)
    count = len(mcp_client.get_connected_servers()) if mcp_client else 0
    return ModelInfoResponse(
        api_version=config.api_version,
        workflow_types=["cicd_investigation"],
        mcp_servers_count=count,
        otel_enabled=config.otel_enabled,
    )
