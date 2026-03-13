from pydantic import BaseModel

from app.core.settings import get_env, get_env_bool, get_env_int


class AppConfig(BaseModel):
    # Database
    database_url: str = get_env(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres:postgres@localhost:5432/agent_db",
    )
    database_url_sync: str = get_env(
        "DATABASE_URL_SYNC",
        "postgresql://postgres:postgres@localhost:5432/agent_db",
    )
    redis_url: str = get_env("REDIS_URL", "")

    # API
    cors_origins: str = get_env("CORS_ORIGINS", "*")
    api_version: str = "1.0.0"

    # LLM
    anthropic_api_key: str = get_env("ANTHROPIC_API_KEY", "")
    llm_model: str = get_env("LLM_MODEL", "claude-sonnet-4-20250514")

    # MCP
    mcp_server_timeout: int = get_env_int("MCP_SERVER_TIMEOUT", 30)
    github_token: str = get_env("GITHUB_TOKEN", "")
    github_default_repo: str = get_env("GITHUB_DEFAULT_REPO", "")
    slack_bot_token: str = get_env("SLACK_BOT_TOKEN", "")
    wiki_repo: str = get_env("WIKI_REPO", "")

    # Policy
    auto_approve_low_risk: bool = get_env_bool("AUTO_APPROVE_LOW_RISK", False)

    # Telemetry
    otel_enabled: bool = get_env_bool("OTEL_ENABLED", False)
    otel_endpoint: str = get_env("OTEL_ENDPOINT", "http://localhost:4317")

    # Rate limiting
    rate_limit_default: str = get_env("RATE_LIMIT_DEFAULT", "60/minute")


config = AppConfig()
