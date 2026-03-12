from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import MCPServerCreateRequest, MCPServerResponse, ToolListResponse
from app.core.database import get_db
from app.mcp.client import MCPClientManager
from app.models.mcp_server import MCPServerConfig

router = APIRouter()


@router.get("/mcp-servers", response_model=list[MCPServerResponse])
async def list_servers(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(MCPServerConfig).order_by(MCPServerConfig.name)
    )
    return result.scalars().all()


@router.post("/mcp-servers", response_model=MCPServerResponse, status_code=201)
async def register_server(
    request: MCPServerCreateRequest,
    db: AsyncSession = Depends(get_db),
):
    server = MCPServerConfig(
        name=request.name,
        transport_type=request.transport_type,
        command=request.command,
        url=request.url,
        args=request.args,
        env_vars=request.env_vars,
    )
    db.add(server)
    await db.commit()
    await db.refresh(server)
    return server


@router.get("/mcp-servers/{server_id}", response_model=MCPServerResponse)
async def get_server(
    server_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MCPServerConfig).where(MCPServerConfig.id == server_id)
    )
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(status_code=404, detail="MCP server not found")
    return server


@router.delete("/mcp-servers/{server_id}", status_code=204)
async def delete_server(
    server_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MCPServerConfig).where(MCPServerConfig.id == server_id)
    )
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(status_code=404, detail="MCP server not found")
    await db.delete(server)
    await db.commit()


@router.post("/mcp-servers/{server_id}/refresh", response_model=MCPServerResponse)
async def refresh_server(
    server_id: UUID,
    req: Request,
    db: AsyncSession = Depends(get_db),
):
    """Reconnect to an MCP server and rediscover its tools."""
    result = await db.execute(
        select(MCPServerConfig).where(MCPServerConfig.id == server_id)
    )
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(status_code=404, detail="MCP server not found")

    mcp_client: MCPClientManager = req.app.state.mcp_client

    # Disconnect if already connected
    if server.name in mcp_client.get_connected_servers():
        await mcp_client.disconnect_server(server.name)

    # Reconnect and discover tools
    try:
        tools = await mcp_client.connect_server(
            name=server.name,
            command=server.command,
            args=server.args or [],
            env=server.env_vars,
        )
        server.capabilities = {"tools": tools}
        server.is_active = True
        await db.commit()
        await db.refresh(server)
    except Exception as e:
        server.is_active = False
        await db.commit()
        await db.refresh(server)
        raise HTTPException(
            status_code=502,
            detail=f"Failed to connect to MCP server: {e}",
        )

    return server


@router.get("/tools", response_model=ToolListResponse)
async def list_tools(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(MCPServerConfig).where(MCPServerConfig.is_active.is_(True))
    )
    servers = result.scalars().all()

    tools = []
    for server in servers:
        if server.capabilities and "tools" in server.capabilities:
            for tool in server.capabilities["tools"]:
                tools.append(
                    {
                        "name": tool.get("name", ""),
                        "description": tool.get("description"),
                        "server_name": server.name,
                        "input_schema": tool.get("inputSchema"),
                    }
                )
    return ToolListResponse(total=len(tools), tools=tools)
