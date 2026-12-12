from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.mcp.base_client import MCPClientError
from app.mcp.tool_registry import ToolValidationError
from app.services.mcp_manager import MCPManager
from app.services.tool_router import IntelligentToolRouter
from tests.conftest import sample_bhavcopy_tools, sample_cm_tools


@pytest.mark.asyncio
async def test_connect_and_discover_both_mcp_servers_independently(test_settings):
    """Covers Requirements 1 & 2: Connecting to both servers and discovering tools into separate registries."""
    manager = MCPManager(test_settings)

    async def fake_cm_discover():
        return sample_cm_tools()

    async def fake_bhav_discover():
        return sample_bhavcopy_tools()

    manager.cm_market._discover_once = AsyncMock(side_effect=fake_cm_discover)
    manager.bhavcopy._discover_once = AsyncMock(side_effect=fake_bhav_discover)
    manager.cm_market.check_freshness = AsyncMock(return_value={"crawlIntervalMinutes": 5})
    manager.bhavcopy.check_freshness = AsyncMock(return_value={"total_symbols": 7117})

    statuses = await manager.initialize_all()

    assert statuses["cm-market"].connected is True
    assert statuses["nse-bhavcopy"].connected is True
    assert statuses["cm-market"].tool_count == 3
    # force_gc is marked read_only=False so read-only count is 6
    assert statuses["nse-bhavcopy"].tool_count == 6
    assert manager.registry.find_tool("cm_get_stock_quote", "cm-market") is not None
    assert manager.registry.find_tool("get_stock_history", "nse-bhavcopy") is not None


@pytest.mark.asyncio
async def test_independent_failure_does_not_disable_other_server(test_settings):
    """Covers Requirement 1 & 8: One unavailable server does not disable the other."""
    manager = MCPManager(test_settings)

    manager.cm_market._discover_once = AsyncMock(side_effect=asyncio.TimeoutError())
    manager.bhavcopy._discover_once = AsyncMock(return_value=sample_bhavcopy_tools())
    manager.bhavcopy.check_freshness = AsyncMock(return_value={"total_symbols": 7117})

    statuses = await manager.initialize_all()

    assert statuses["cm-market"].connected is False
    assert statuses["cm-market"].last_error is not None
    assert statuses["nse-bhavcopy"].connected is True
    assert statuses["nse-bhavcopy"].tool_count == 6


def test_router_selects_cm_market_for_current_queries(populated_registry):
    """Covers Requirement 3: Current market queries route exclusively to cm-market."""
    router = IntelligentToolRouter(populated_registry)

    for q in [
        "What is the current price of TCS?",
        "Show today's top gainers.",
        "What are the current top losers?",
        "Check the current market status.",
    ]:
        plan = router.route(q)
        assert plan.route_mode == "current", f"Query failed: {q}"
        assert plan.selected_servers == ["cm-market"], f"Unexpected servers for '{q}': {plan.selected_servers}"


def test_router_selects_bhavcopy_for_historical_queries(populated_registry):
    """Covers Requirement 4: Historical queries route exclusively to nse-bhavcopy."""
    router = IntelligentToolRouter(populated_registry)

    for q in [
        "Show TCS stock prices for the last three years.",
        "Compare Infosys and Wipro over five years.",
        "What was Reliance's closing price on 1 January 2025?",
        "Analyse historical trading volumes for HDFCBANK.",
    ]:
        plan = router.route(q)
        assert plan.route_mode == "historical", f"Query failed: {q}"
        assert plan.selected_servers == ["nse-bhavcopy"], f"Unexpected servers for '{q}': {plan.selected_servers}"


def test_router_selects_both_servers_for_mixed_queries(populated_registry):
    """Covers Requirement 5: Mixed queries select both cm-market and nse-bhavcopy."""
    router = IntelligentToolRouter(populated_registry)

    for q in [
        "Compare today's TCS price with its historical performance.",
        "Find stocks near their 52-week highs and check their current prices.",
        "Identify stocks with unusual historical volume and retrieve their latest quotes.",
    ]:
        plan = router.route(q)
        assert plan.route_mode == "mixed", f"Query failed: {q}"
        assert set(plan.selected_servers) == {"cm-market", "nse-bhavcopy"}


def test_tool_argument_validation_and_security(populated_registry):
    """Covers Requirement 6: Schema validation, normalization, and blocking non-read-only tools."""
    # Valid normalization: lowercase symbol -> uppercase
    valid = populated_registry.validate_and_normalize_args(
        "cm-market", "cm_get_stock_quote", {"symbol": " tcs "}
    )
    assert valid == {"symbol": "TCS"}

    # Missing truly required parameter
    with pytest.raises(ToolValidationError):
        populated_registry.validate_and_normalize_args("cm-market", "cm_get_stock_quote", {})

    # Unexpected extra parameter when additionalProperties=False
    with pytest.raises(ToolValidationError):
        populated_registry.validate_and_normalize_args(
            "cm-market", "cm_get_stock_quote", {"symbol": "TCS", "injected": True}
        )

    # Admin/mutating tool blocked from autonomous execution
    with pytest.raises(ToolValidationError):
        populated_registry.validate_and_normalize_args("nse-bhavcopy", "force_gc", {})


@pytest.mark.asyncio
async def test_missing_or_invalid_stock_symbol_raises_clean_mcp_error(test_settings):
    """Covers Requirement 7: Missing or invalid stock symbols surface clear MCP error without fabrication."""
    manager = MCPManager(test_settings)
    manager.registry.set_server_tools("cm-market", sample_cm_tools())
    manager.cm_market.connected = True

    manager.cm_market._call_once = AsyncMock(
        side_effect=MCPClientError("Symbol 'INVALIDXYZ' not found in NSE CM market.")
    )

    with pytest.raises(MCPClientError, match="INVALIDXYZ"):
        await manager.call_tool("cm_get_stock_quote", {"symbol": "INVALIDXYZ"})


@pytest.mark.asyncio
async def test_server_timeout_triggers_bounded_retries_and_fails_gracefully(test_settings):
    """Covers Requirement 8: Server timeouts trigger bounded retries and mark connection unhealthy."""
    manager = MCPManager(test_settings)
    manager.registry.set_server_tools("nse-bhavcopy", sample_bhavcopy_tools())
    manager.bhavcopy.connected = True

    mock_call = AsyncMock(side_effect=asyncio.TimeoutError())
    manager.bhavcopy._call_once = mock_call

    with pytest.raises(MCPClientError, match="timed out"):
        await manager.call_tool("get_52_week_high_low", {"symbol": "TCS"})

    # max_retries=1 => 2 total attempts
    assert mock_call.call_count == 2
    assert manager.bhavcopy.connected is False
