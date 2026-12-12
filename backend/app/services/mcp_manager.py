from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from app.config import Settings
from app.mcp.base_client import BaseMCPClient
from app.mcp.bhavcopy import BhavcopyClient
from app.mcp.cm_market import CMMarketClient
from app.mcp.tool_registry import ToolRegistry, ToolValidationError
from app.models.schemas import MCPServerStatus, MCPToolInfo, ServerName

logger = logging.getLogger(__name__)


class MCPManager:
    """Manages independent connections and tool registries for both NSE MCP servers."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.registry = ToolRegistry()
        self.cm_market = CMMarketClient(
            url=settings.nse_cm_market_url,
            registry=self.registry,
            connect_timeout=settings.mcp_connect_timeout_seconds,
            call_timeout=settings.mcp_call_timeout_seconds,
            max_retries=settings.mcp_max_retries,
            retry_base_delay=settings.mcp_retry_base_delay_seconds,
        )
        self.bhavcopy = BhavcopyClient(
            url=settings.nse_bhavcopy_url,
            registry=self.registry,
            connect_timeout=settings.mcp_connect_timeout_seconds,
            call_timeout=settings.mcp_call_timeout_seconds,
            max_retries=settings.mcp_max_retries,
            retry_base_delay=settings.mcp_retry_base_delay_seconds,
        )
        self.clients: Dict[ServerName, BaseMCPClient] = {
            "cm-market": self.cm_market,
            "nse-bhavcopy": self.bhavcopy,
        }

    async def initialize_all(self) -> Dict[ServerName, MCPServerStatus]:
        """Discover tools from both servers independently; one failure never disables the other."""
        await asyncio.gather(
            self._safe_discover(self.cm_market),
            self._safe_discover(self.bhavcopy),
        )
        return self.get_statuses()

    async def _safe_discover(self, client: BaseMCPClient) -> None:
        try:
            await client.discover_tools()
            try:
                freshness = await client.check_freshness()
                if freshness is not None:
                    client.freshness = freshness
            except Exception as exc:
                logger.debug("Freshness probe skipped for '%s': %s", client.server_name, exc)
        except Exception as exc:
            logger.error("Startup discovery failed for '%s': %s", client.server_name, exc)

    async def reconnect(self, server: Optional[ServerName] = None) -> Dict[ServerName, MCPServerStatus]:
        if server:
            await self._safe_discover(self.clients[server])
        else:
            await self.initialize_all()
        return self.get_statuses()

    async def health_check_all(self) -> Dict[ServerName, MCPServerStatus]:
        await asyncio.gather(
            self.cm_market.check_health(),
            self.bhavcopy.check_health(),
            return_exceptions=True,
        )
        return self.get_statuses()

    def get_statuses(self) -> Dict[ServerName, MCPServerStatus]:
        return {
            "cm-market": self.cm_market.get_status(),
            "nse-bhavcopy": self.bhavcopy.get_status(),
        }

    def list_tools(self, server: Optional[ServerName] = None) -> List[MCPToolInfo]:
        if server:
            return self.registry.get_server_tools(server, include_restricted=False)
        return self.registry.get_all_tools(include_restricted=False)

    async def call_tool(
        self,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
        preferred_server: Optional[ServerName] = None,
    ) -> Dict[str, Any]:
        """Resolve a tool by registry and execute it on its owning server."""
        tool_info = self.registry.find_tool(tool_name, preferred_server=preferred_server)
        if not tool_info:
            raise ToolValidationError(
                f"Tool '{tool_name}' was not found in discovered MCP registries."
            )
        client = self.clients[tool_info.server]
        # Auto-attempt lazy reconnect if server was disconnected on startup
        if not client.connected and not self.registry.get_server_tools(tool_info.server):
            await client.discover_tools()
        return await client.call_tool(tool_name, arguments)
