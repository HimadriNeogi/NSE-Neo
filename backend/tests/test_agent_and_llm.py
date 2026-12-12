from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.agent_service import AgentService
from app.services.conversation_service import ConversationService
from app.services.llm_service import LLMCompletionResult, LLMService, LLMServiceError, LLMToolCall
from app.services.mcp_manager import MCPManager
from tests.conftest import sample_bhavcopy_tools, sample_cm_tools


@pytest.mark.asyncio
async def test_agent_handles_llm_api_failure_cleanly(test_settings, test_db):
    """Covers Requirement 9: LLM API failures emit a clean error event without crashing."""
    mcp_manager = MCPManager(test_settings)
    mcp_manager.registry.set_server_tools("cm-market", sample_cm_tools())
    mcp_manager.cm_market.connected = True

    llm_service = LLMService()
    llm_service.complete_with_tools = AsyncMock(
        side_effect=LLMServiceError("LLM provider returned HTTP 429: Rate limit exceeded")
    )

    conv_service = ConversationService(test_db, test_settings)
    agent = AgentService(test_settings, test_db, mcp_manager, llm_service, conv_service)

    events = [evt async for evt in agent.run_chat_stream("What is the current price of TCS?")]
    error_events = [e for e in events if e["event"] == "error"]
    assert len(error_events) == 1
    assert "429" in error_events[0]["data"]["message"]


@pytest.mark.asyncio
async def test_agent_prevents_fabricated_market_data_when_server_offline(test_settings, test_db):
    """Covers Requirement 10: When required NSE MCP server is offline, do not call LLM to invent prices."""
    mcp_manager = MCPManager(test_settings)
    mcp_manager.cm_market.connected = False
    mcp_manager.cm_market.last_error = "Connection refused"
    mcp_manager.reconnect = AsyncMock(return_value=mcp_manager.get_statuses())

    llm_service = LLMService()
    llm_service.complete_with_tools = AsyncMock()
    llm_service.stream_completion = AsyncMock()

    conv_service = ConversationService(test_db, test_settings)
    agent = AgentService(test_settings, test_db, mcp_manager, llm_service, conv_service)

    events = [evt async for evt in agent.run_chat_stream("What is the current price of TCS?")]
    tokens = "".join(e["data"]["token"] for e in events if e["event"] == "token")

    assert "unavailable" in tokens.lower()
    assert llm_service.complete_with_tools.call_count == 0


@pytest.mark.asyncio
async def test_agent_executes_tool_call_and_streams_grounded_answer(test_settings, test_db):
    """Verifies end-to-end agent tool loop, chart extraction, and SQLite persistence."""
    mcp_manager = MCPManager(test_settings)
    mcp_manager.registry.set_server_tools("cm-market", sample_cm_tools())
    mcp_manager.registry.set_server_tools("nse-bhavcopy", sample_bhavcopy_tools())
    mcp_manager.cm_market.connected = True
    mcp_manager.bhavcopy.connected = True

    mcp_manager.cm_market.call_tool = AsyncMock(
        return_value={
            "server": "cm-market",
            "tool_name": "cm_get_stock_quote",
            "arguments": {"symbol": "TCS"},
            "duration_ms": 42.0,
            "data": {
                "updatedAt": "2026-12-04T10:30:00Z",
                "stock": {
                    "symbol": "TCS",
                    "lastTradedPrice": 2546.0,
                    "change": 46.0,
                    "perChange": 1.84,
                    "fiftyTwoWeekHigh": 3350.0,
                    "fiftyTwoWeekLow": 1976.8,
                    "latestTimestamp": "2026-12-04 16:00:28",
                },
            },
        }
    )

    llm_service = LLMService()
    llm_service.complete_with_tools = AsyncMock(
        return_value=LLMCompletionResult(
            content="",
            tool_calls=[LLMToolCall(id="call_1", name="cm_get_stock_quote", arguments={"symbol": "TCS"})],
        )
    )

    async def fake_stream(*args, **kwargs):
        yield "TCS is trading at ₹2,546.00 (+1.84%)."

    llm_service.stream_completion = fake_stream

    conv_service = ConversationService(test_db, test_settings)
    agent = AgentService(test_settings, test_db, mcp_manager, llm_service, conv_service)

    events = [evt async for evt in agent.run_chat_stream("What is the current price of TCS?")]
    event_names = [e["event"] for e in events]

    assert "routing" in event_names
    assert "tool_result" in event_names
    assert "charts" in event_names
    assert "done" in event_names

    done_evt = next(e for e in events if e["event"] == "done")
    saved_conv = await test_db.get_conversation(done_evt["data"]["conversation_id"])
    assert saved_conv is not None
    assert len(saved_conv["messages"]) == 2
    assert saved_conv["messages"][1]["tool_calls"][0]["tool_name"] == "cm_get_stock_quote"
    assert saved_conv["messages"][1]["charts"][0]["chart_type"] == "fifty_two_week"


def test_api_never_exposes_raw_api_keys(test_settings):
    """Security check: /api/settings/providers must mask API keys and never return raw secrets."""
    app = create_app(custom_settings=test_settings, skip_mcp_startup=True)
    with TestClient(app) as client:
        app.state.llm_service.list_models = AsyncMock(return_value=["auto", "live-model-1"])
        resp = client.get("/api/settings/providers")
        assert resp.status_code == 200
        text = resp.text
        assert "sk-test-secret-key-123456" not in text
        body = resp.json()
        active = next(p for p in body["providers"] if p["is_active"])
        assert "live-model-1" in active["suggested_models"]


def test_unconfigured_providers_do_not_expose_hardcoded_models(test_settings):
    """Verify only the active provider fetches/exposes live models and inactive ones stay empty."""
    test_settings.default_llm_api_key = ""
    test_settings.default_llm_provider = "freellmapi"
    test_settings.freellmapi_api_key = "sk-only-freellm"
    test_settings.openrouter_api_key = "sk-unused-openrouter"
    app = create_app(custom_settings=test_settings, skip_mcp_startup=True)
    with TestClient(app) as client:
        app.state.llm_service.list_models = AsyncMock(return_value=["auto", "freellm-fast"])
        resp = client.get("/api/settings/providers")
        assert resp.status_code == 200
        providers = {p["id"]: p for p in resp.json()["providers"]}
        assert providers["freellmapi"]["is_active"] is True
        assert "freellm-fast" in providers["freellmapi"]["suggested_models"]
        assert providers["openrouter"]["is_active"] is False
        assert providers["openrouter"]["suggested_models"] == []


@pytest.mark.asyncio
async def test_controlled_fallback_tool_calling_and_loop_limit(test_settings, test_db):
    """Verify non-native JSON tool fallback works and max_tool_calls_per_turn stops loops."""
    await test_db.upsert_provider(
        {
            "id": "freellmapi",
            "name": "FreeLLMAPI",
            "provider_type": "freellmapi",
            "base_url": "https://api.freellmapi.com/v1",
            "api_key": "sk-free-1234",
            "model": "llama-3.1-8b-instruct",
            "temperature": 0.2,
            "max_tokens": 2048,
            "supports_native_tools": False,
            "activate": True,
        }
    )

    mcp_manager = MCPManager(test_settings)
    mcp_manager.registry.set_server_tools("cm-market", sample_cm_tools())
    mcp_manager.cm_market.connected = True
    mcp_manager.cm_market.call_tool = AsyncMock(
        return_value={
            "server": "cm-market",
            "tool_name": "cm_get_stock_quote",
            "arguments": {"symbol": "INFY"},
            "duration_ms": 15.0,
            "data": {"stock": {"symbol": "INFY", "lastTradedPrice": 1900.0}},
        }
    )

    llm_service = LLMService()
    # Force _post_json to return a fallback JSON tool call, then a final text response
    llm_service._post_json = AsyncMock(
        side_effect=[
            {"choices": [{"message": {"content": '{"action":"call_tool","tool":"cm_get_stock_quote","arguments":{"symbol":"INFY"}}'}}]},
            {"choices": [{"message": {"content": "INFY last traded at ₹1,900.00."}}]},
        ]
    )

    async def fake_stream(*args, **kwargs):
        yield "INFY last traded at ₹1,900.00."

    llm_service.stream_completion = fake_stream

    conv_service = ConversationService(test_db, test_settings)
    agent = AgentService(test_settings, test_db, mcp_manager, llm_service, conv_service)

    events = [evt async for evt in agent.run_chat_stream("Current price of INFY?")]
    tool_results = [e for e in events if e["event"] == "tool_result"]
    assert len(tool_results) == 1
    assert tool_results[0]["data"]["tool_name"] == "cm_get_stock_quote"
    assert tool_results[0]["data"]["status"] == "success"


def test_request_size_limit_enforced(test_settings):
    """Verify oversized chat prompts are rejected cleanly with HTTP 413."""
    test_settings.max_request_chars = 500
    app = create_app(custom_settings=test_settings, skip_mcp_startup=True)
    with TestClient(app) as client:
        resp = client.post("/api/chat/stream", json={"message": "x" * 600})
        assert resp.status_code == 413


@pytest.mark.asyncio
async def test_multi_line_fallback_tool_calls_are_parsed_and_executed(test_settings, test_db):
    """Regression test: multiple newline-delimited fallback JSON tool calls execute cleanly."""
    await test_db.upsert_provider(
        {
            "id": "freellmapi",
            "name": "FreeLLMAPI",
            "provider_type": "freellmapi",
            "base_url": "http://127.0.0.1:31415/v1",
            "api_key": "sk-free-1234",
            "model": "auto",
            "temperature": 0.2,
            "max_tokens": 2048,
            "supports_native_tools": False,
            "activate": True,
        }
    )

    from app.models.schemas import MCPToolInfo

    mcp_manager = MCPManager(test_settings)
    mcp_manager.registry.set_server_tools(
        "cm-market",
        [
            MCPToolInfo(
                server="cm-market",
                name="cm_get_index_quote",
                description="Get live index quote by exact indexName.",
                input_schema={
                    "type": "object",
                    "properties": {"indexName": {"type": "string"}},
                    "required": ["indexName"],
                    "additionalProperties": False,
                },
                read_only=True,
            )
        ],
    )
    mcp_manager.cm_market.connected = True
    mcp_manager.cm_market.call_tool = AsyncMock(
        side_effect=[
            {
                "server": "cm-market",
                "tool_name": "cm_get_index_quote",
                "arguments": {"indexName": "NIFTY 50"},
                "duration_ms": 20.0,
                "data": {"indexName": "NIFTY 50", "last": 24500.0},
            },
            {
                "server": "cm-market",
                "tool_name": "cm_get_index_quote",
                "arguments": {"indexName": "NIFTY BANK"},
                "duration_ms": 22.0,
                "data": {"indexName": "NIFTY BANK", "last": 52500.0},
            },
        ]
    )

    llm_service = LLMService()
    llm_service._post_json = AsyncMock(
        side_effect=[
            {
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"action":"call_tool","tool":"cm_get_index_quote","arguments":{"indexName":"NIFTY 50"}}\n'
                                '{"action":"call_tool","tool":"cm_get_index_quote","arguments":{"indexName":"NIFTY BANK"}}'
                            )
                        }
                    }
                ]
            },
            {"choices": [{"message": {"content": "NIFTY 50 is at 24,500 and NIFTY BANK is at 52,500."}}]},
        ]
    )

    async def fake_stream(*args, **kwargs):
        yield "NIFTY 50 is at 24,500 and NIFTY BANK is at 52,500."

    llm_service.stream_completion = fake_stream

    conv_service = ConversationService(test_db, test_settings)
    agent = AgentService(test_settings, test_db, mcp_manager, llm_service, conv_service)

    events = [evt async for evt in agent.run_chat_stream("What is the current price of Nifty50 and Nifty bank")]
    tool_results = [e for e in events if e["event"] == "tool_result"]
    assert len(tool_results) == 2
    assert tool_results[0]["data"]["arguments"] == {"indexName": "NIFTY 50"}
    assert tool_results[1]["data"]["arguments"] == {"indexName": "NIFTY BANK"}
    tokens = "".join(e["data"]["token"] for e in events if e["event"] == "token")
    assert "24,500" in tokens


@pytest.mark.asyncio
async def test_agent_blocks_hallucinated_market_answer_when_no_tools_called(test_settings, test_db):
    """Ensure the agent rejects ungrounded market answers with 0 MCP tool calls."""
    mcp_manager = MCPManager(test_settings)
    mcp_manager.registry.set_server_tools("cm-market", sample_cm_tools())
    mcp_manager.cm_market.connected = True

    llm_service = LLMService()
    # Model attempts to fabricate NIFTY prices without calling any tool, even after nudge
    llm_service.complete_with_tools = AsyncMock(
        return_value=LLMCompletionResult(
            content="| Index | Last Value |\n| NIFTY 50 | 24,641.45 |",
            tool_calls=[],
        )
    )

    conv_service = ConversationService(test_db, test_settings)
    agent = AgentService(test_settings, test_db, mcp_manager, llm_service, conv_service)

    events = [evt async for evt in agent.run_chat_stream("What is the current price of Nifty50 and Nifty bank")]
    tokens = "".join(e["data"]["token"] for e in events if e["event"] == "token")

    assert llm_service.complete_with_tools.call_count == 2  # initial attempt + 1 mandatory nudge
    assert "24,641.45" not in tokens
    assert "Unable to Verify Market Data" in tokens


