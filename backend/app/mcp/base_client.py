from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from app.mcp.tool_registry import ToolRegistry, classify_tool_read_only
from app.models.schemas import MCPServerStatus, MCPToolInfo, ServerName

logger = logging.getLogger(__name__)


class MCPClientError(RuntimeError):
    """Raised when an MCP server call fails after bounded retries."""


class BaseMCPClient:
    """Resilient Streamable HTTP MCP client for an NSE MCP server."""

    server_name: ServerName

    def __init__(
        self,
        server_name: ServerName,
        url: str,
        registry: ToolRegistry,
        connect_timeout: float = 15.0,
        call_timeout: float = 30.0,
        max_retries: int = 2,
        retry_base_delay: float = 0.75,
    ) -> None:
        self.server_name = server_name
        self.url = url
        self.registry = registry
        self.connect_timeout = connect_timeout
        self.call_timeout = call_timeout
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay

        self.connected: bool = False
        self.server_info: Optional[Dict[str, Any]] = None
        self.instructions: Optional[str] = None
        self.last_checked: Optional[datetime] = None
        self.last_error: Optional[str] = None
        self.freshness: Optional[Dict[str, Any]] = None
        self._lock = asyncio.Lock()

    def _build_http_client(self) -> httpx2.AsyncClient:
        return create_mcp_http_client(
            headers={"User-Agent": "NSE-Intelligence-MCP-Client/1.0"},
            timeout=httpx2.Timeout(self.connect_timeout, read=self.call_timeout),
        )

    async def discover_tools(self) -> List[MCPToolInfo]:
        """Connect to the MCP server, initialize session, and discover available tools."""
        async with self._lock:
            last_exc: Optional[Exception] = None
            for attempt in range(self.max_retries + 1):
                try:
                    tools = await self._discover_once()
                    self.registry.set_server_tools(self.server_name, tools)
                    self.connected = True
                    self.last_error = None
                    self.last_checked = datetime.now(timezone.utc)
                    logger.info(
                        "Connected to MCP server '%s' (%s): discovered %d tools",
                        self.server_name,
                        self.url,
                        len(tools),
                    )
                    return tools
                except Exception as exc:
                    last_exc = exc
                    self.last_error = _format_exception(exc)
                    logger.warning(
                        "Discovery attempt %d/%d failed for '%s': %s",
                        attempt + 1,
                        self.max_retries + 1,
                        self.server_name,
                        self.last_error,
                    )
                    if attempt < self.max_retries and _is_retryable(exc):
                        await asyncio.sleep(self.retry_base_delay * (2**attempt))
                    else:
                        break

            self.connected = False
            self.last_checked = datetime.now(timezone.utc)
            raise MCPClientError(
                f"Failed to connect to '{self.server_name}' ({self.url}): {self.last_error or last_exc}"
            )

    async def _discover_once(self) -> List[MCPToolInfo]:
        http_client = self._build_http_client()
        async with http_client:
            async with streamable_http_client(self.url, http_client=http_client) as streams:
                read_stream, write_stream = streams[0], streams[1]
                async with ClientSession(
                    read_stream,
                    write_stream,
                    read_timeout_seconds=self.call_timeout,
                ) as session:
                    init_result = await asyncio.wait_for(
                        session.initialize(),
                        timeout=self.connect_timeout,
                    )
                    init_dict = (
                        init_result.model_dump()
                        if hasattr(init_result, "model_dump")
                        else {"raw": str(init_result)}
                    )
                    self.server_info = init_dict.get("server_info")
                    self.instructions = init_dict.get("instructions")

                    tools_result = await asyncio.wait_for(
                        session.list_tools(),
                        timeout=self.connect_timeout,
                    )
                    discovered: List[MCPToolInfo] = []
                    for tool in tools_result.tools:
                        schema = getattr(tool, "input_schema", None)
                        if schema is None:
                            schema = getattr(tool, "inputSchema", {}) or {}
                        discovered.append(
                            MCPToolInfo(
                                server=self.server_name,
                                name=tool.name,
                                description=tool.description or "",
                                input_schema=schema,
                                read_only=classify_tool_read_only(tool.name),
                            )
                        )
                    return discovered

    async def call_tool(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Validate arguments and invoke a discovered MCP tool with bounded retries."""
        validated_args = self.registry.validate_and_normalize_args(
            self.server_name, tool_name, arguments
        )

        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            started = time.perf_counter()
            try:
                parsed = await self._call_once(tool_name, validated_args)
                duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
                self.connected = True
                self.last_error = None
                self.last_checked = datetime.now(timezone.utc)
                return {
                    "server": self.server_name,
                    "tool_name": tool_name,
                    "arguments": validated_args,
                    "data": parsed,
                    "duration_ms": duration_ms,
                }
            except Exception as exc:
                last_exc = exc
                err_msg = _format_exception(exc)
                logger.warning(
                    "Tool call '%s.%s' attempt %d/%d failed: %s",
                    self.server_name,
                    tool_name,
                    attempt + 1,
                    self.max_retries + 1,
                    err_msg,
                )
                if attempt < self.max_retries and _is_retryable(exc):
                    await asyncio.sleep(self.retry_base_delay * (2**attempt))
                    continue
                self.last_error = err_msg
                if _is_connection_error(exc):
                    self.connected = False
                self.last_checked = datetime.now(timezone.utc)
                raise MCPClientError(f"[{self.server_name}] Tool '{tool_name}' failed: {err_msg}") from exc

        raise MCPClientError(f"[{self.server_name}] Tool '{tool_name}' failed: {last_exc}")

    async def _call_once(self, tool_name: str, validated_args: Dict[str, Any]) -> Any:
        http_client = self._build_http_client()
        async with http_client:
            async with streamable_http_client(self.url, http_client=http_client) as streams:
                read_stream, write_stream = streams[0], streams[1]
                async with ClientSession(
                    read_stream,
                    write_stream,
                    read_timeout_seconds=self.call_timeout,
                ) as session:
                    await asyncio.wait_for(session.initialize(), timeout=self.connect_timeout)
                    result = await asyncio.wait_for(
                        session.call_tool(tool_name, validated_args),
                        timeout=self.call_timeout,
                    )
                    return _parse_call_tool_result(result, self.server_name, tool_name)

    async def check_freshness(self) -> Optional[Dict[str, Any]]:
        """Override in subclasses to query server-specific data freshness."""
        return None

    async def check_health(self) -> MCPServerStatus:
        """Verify connection & freshness without crashing if server is down."""
        try:
            if not self.registry.get_server_tools(self.server_name):
                await self.discover_tools()
            freshness = await self.check_freshness()
            if freshness is not None:
                self.freshness = freshness
        except Exception as exc:
            self.last_error = _format_exception(exc)
            if _is_connection_error(exc):
                self.connected = False
            self.last_checked = datetime.now(timezone.utc)

        return self.get_status()

    def get_status(self) -> MCPServerStatus:
        tools = self.registry.get_server_tools(self.server_name, include_restricted=False)
        return MCPServerStatus(
            server=self.server_name,
            url=self.url,
            connected=self.connected,
            server_info=self.server_info,
            instructions=self.instructions,
            tool_count=len(tools),
            tools=tools,
            last_checked=self.last_checked,
            last_error=self.last_error,
            freshness=self.freshness,
        )


def _parse_call_tool_result(result: Any, server_name: str, tool_name: str) -> Any:
    is_error = getattr(result, "is_error", False)
    contents = getattr(result, "content", []) or []
    texts: List[str] = []
    for item in contents:
        text = getattr(item, "text", None)
        if text is not None:
            texts.append(text)
        elif hasattr(item, "model_dump"):
            texts.append(json.dumps(item.model_dump()))
        else:
            texts.append(str(item))

    combined = "\n".join(texts).strip()
    if is_error:
        raise MCPClientError(combined or f"Remote tool '{tool_name}' on '{server_name}' returned an error.")

    if not combined:
        return {}

    try:
        return json.loads(combined)
    except json.JSONDecodeError:
        return {"text": combined}


def _format_exception(exc: BaseException) -> str:
    if isinstance(exc, BaseExceptionGroup):
        parts = [_format_exception(e) for e in exc.exceptions]
        return "; ".join(parts)
    if isinstance(exc, asyncio.TimeoutError):
        return "Request timed out while waiting for NSE MCP server."
    return f"{type(exc).__name__}: {exc}"


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, BaseExceptionGroup):
        return any(_is_retryable(e) for e in exc.exceptions)
    msg = str(exc).lower()
    if isinstance(exc, (asyncio.TimeoutError, httpx2.TimeoutException, httpx2.ConnectError, httpx2.RemoteProtocolError)):
        return True
    if any(code in msg for code in ("429", "500", "502", "503", "504", "rate limit", "temporarily")):
        return True
    return False


def _is_connection_error(exc: BaseException) -> bool:
    if isinstance(exc, BaseExceptionGroup):
        return any(_is_connection_error(e) for e in exc.exceptions)
    return isinstance(
        exc,
        (
            asyncio.TimeoutError,
            httpx2.TimeoutException,
            httpx2.ConnectError,
            httpx2.NetworkError,
            ConnectionError,
        ),
    )
