from __future__ import annotations

from typing import Any, Dict, Optional

from app.mcp.base_client import BaseMCPClient
from app.mcp.tool_registry import ToolRegistry


class CMMarketClient(BaseMCPClient):
    """Client for NSE Capital Market Live Data MCP server (`cm-market`)."""

    def __init__(
        self,
        url: str,
        registry: ToolRegistry,
        connect_timeout: float = 15.0,
        call_timeout: float = 30.0,
        max_retries: int = 2,
        retry_base_delay: float = 0.75,
    ) -> None:
        super().__init__(
            server_name="cm-market",
            url=url,
            registry=registry,
            connect_timeout=connect_timeout,
            call_timeout=call_timeout,
            max_retries=max_retries,
            retry_base_delay=retry_base_delay,
        )

    async def check_freshness(self) -> Optional[Dict[str, Any]]:
        """Query `cm_get_data_status` (if discovered) to report intraday data freshness."""
        if not self.registry.find_tool("cm_get_data_status", preferred_server="cm-market"):
            return None
        res = await self.call_tool("cm_get_data_status", {})
        return res.get("data")
