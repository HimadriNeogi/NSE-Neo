from __future__ import annotations

from fastapi import APIRouter, Request

from app.models.schemas import ServerName

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("")
async def get_health(request: Request):
    """Return backend health and connection status for both NSE MCP servers."""
    mcp_manager = request.app.state.mcp_manager
    statuses = mcp_manager.get_statuses()
    return {
        "status": "ok",
        "servers": {k: v.model_dump() for k, v in statuses.items()},
    }


@router.post("/check")
async def run_health_check(request: Request):
    """Actively probe both NSE MCP servers and refresh data freshness metadata."""
    mcp_manager = request.app.state.mcp_manager
    statuses = await mcp_manager.health_check_all()
    return {
        "status": "ok",
        "servers": {k: v.model_dump() for k, v in statuses.items()},
    }


@router.post("/reconnect/{server}")
async def reconnect_server(server: ServerName, request: Request):
    """Reconnect to a specific NSE MCP server and re-discover its tools."""
    mcp_manager = request.app.state.mcp_manager
    statuses = await mcp_manager.reconnect(server)
    return {
        "status": "ok",
        "server": statuses[server].model_dump(),
    }


@router.get("/tools")
async def list_discovered_tools(request: Request, server: ServerName | None = None):
    """Return discovered read-only tools from the MCP registries."""
    mcp_manager = request.app.state.mcp_manager
    tools = mcp_manager.list_tools(server)
    return {"tools": [t.model_dump() for t in tools]}
