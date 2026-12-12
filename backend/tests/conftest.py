from __future__ import annotations

from pathlib import Path
from typing import List

import pytest

from app.config import Settings
from app.mcp.tool_registry import ToolRegistry
from app.models.database import Database
from app.models.schemas import MCPToolInfo


def sample_cm_tools() -> List[MCPToolInfo]:
    return [
        MCPToolInfo(
            server="cm-market",
            name="cm_get_stock_quote",
            description="Get latest live quote for a specific NSE CM stock by exact symbol.",
            input_schema={
                "type": "object",
                "properties": {"symbol": {"type": "string"}},
                "required": ["symbol"],
                "additionalProperties": False,
            },
            read_only=True,
        ),
        MCPToolInfo(
            server="cm-market",
            name="nse_get_market_movers",
            description="Get top N gainers and top N losers today across NSE.",
            input_schema={
                "type": "object",
                "properties": {
                    "indexName": {"type": "string"},
                    "limit": {"type": "integer"},
                },
                "required": ["indexName", "limit"],
                "additionalProperties": False,
            },
            read_only=True,
        ),
        MCPToolInfo(
            server="cm-market",
            name="cm_get_data_status",
            description="Check freshness of NSE live market data.",
            input_schema={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
            read_only=True,
        ),
    ]


def sample_bhavcopy_tools() -> List[MCPToolInfo]:
    return [
        MCPToolInfo(
            server="nse-bhavcopy",
            name="get_stock_history",
            description="Get daily OHLCV historical stock prices for an NSE symbol.",
            input_schema={
                "type": "object",
                "properties": {
                    "symbol": {"type": "string"},
                    "months": {"type": "integer"},
                    "endDate": {"type": "string"},
                },
                "required": ["symbol", "months", "endDate"],
                "additionalProperties": False,
            },
            read_only=True,
        ),
        MCPToolInfo(
            server="nse-bhavcopy",
            name="compare_stocks",
            description="Compare multiple NSE stocks side-by-side over a time period.",
            input_schema={
                "type": "object",
                "properties": {
                    "symbols": {"type": "array", "items": {"type": "string"}},
                    "months": {"type": "integer"},
                },
                "required": ["symbols", "months"],
                "additionalProperties": False,
            },
            read_only=True,
        ),
        MCPToolInfo(
            server="nse-bhavcopy",
            name="get_ltp_by_date",
            description="Returns the closing price for a given NSE symbol on a specific historical date.",
            input_schema={
                "type": "object",
                "properties": {
                    "symbol": {"type": "string"},
                    "date": {"type": "string"},
                },
                "required": ["symbol", "date"],
                "additionalProperties": False,
            },
            read_only=True,
        ),
        MCPToolInfo(
            server="nse-bhavcopy",
            name="get_52_week_high_low",
            description="Get 52-week high and low prices for an NSE stock.",
            input_schema={
                "type": "object",
                "properties": {"symbol": {"type": "string"}},
                "required": ["symbol"],
                "additionalProperties": False,
            },
            read_only=True,
        ),
        MCPToolInfo(
            server="nse-bhavcopy",
            name="get_volume_analysis",
            description="Analyse trading volume trends and unusual volume spike days for an NSE stock.",
            input_schema={
                "type": "object",
                "properties": {"symbol": {"type": "string"}, "days": {"type": "integer"}},
                "required": ["symbol", "days"],
                "additionalProperties": False,
            },
            read_only=True,
        ),
        MCPToolInfo(
            server="nse-bhavcopy",
            name="get_market_breadth",
            description="Get overall NSE market breadth (advances/declines) for a trading date.",
            input_schema={
                "type": "object",
                "properties": {"date": {"type": "string"}},
                "required": ["date"],
                "additionalProperties": False,
            },
            read_only=True,
        ),
        MCPToolInfo(
            server="nse-bhavcopy",
            name="force_gc",
            description="Admin cache eviction tool.",
            input_schema={"type": "object", "properties": {}, "required": []},
            read_only=False,
        ),
    ]


@pytest.fixture
def populated_registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.set_server_tools("cm-market", sample_cm_tools())
    reg.set_server_tools("nse-bhavcopy", sample_bhavcopy_tools())
    return reg


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        database_path=str(tmp_path / "test_nse.db"),
        default_llm_api_key="sk-test-secret-key-123456",
        mcp_max_retries=1,
        mcp_retry_base_delay_seconds=0.01,
        max_tool_calls_per_turn=4,
    )


@pytest.fixture
async def test_db(test_settings: Settings) -> Database:
    db = Database(test_settings.database_path)
    await db.initialize(test_settings)
    return db
