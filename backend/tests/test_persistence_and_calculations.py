from __future__ import annotations

import pytest

from app.services.conversation_service import ConversationService
from app.services.market_analysis import extract_charts_and_metrics
from app.utils.calculations import (
    calculate_52w_position,
    calculate_annualized_volatility,
    calculate_cagr,
    calculate_max_drawdown,
    calculate_moving_average,
    calculate_percentage_return,
)


@pytest.mark.asyncio
async def test_conversation_history_persistence_and_context_compaction(test_settings, test_db):
    """Covers Requirement 11: Create, rename, search, restore, delete, and bounded context window."""
    conv = await test_db.create_conversation(title="TCS Research", provider_id="openrouter", model="gpt-4o-mini")
    cid = conv["id"]

    await test_db.add_message(cid, "user", "Check TCS live price")
    await test_db.add_message(cid, "assistant", "TCS LTP is ₹2,546.00")

    listed = await test_db.list_conversations(search="TCS")
    assert len(listed) == 1
    assert listed[0]["message_count"] == 2

    renamed = await test_db.rename_conversation(cid, "TCS Deep Dive")
    assert renamed is not None
    assert renamed["title"] == "TCS Deep Dive"

    restored = await test_db.get_conversation(cid)
    assert restored is not None
    assert len(restored["messages"]) == 2
    assert restored["messages"][1]["content"] == "TCS LTP is ₹2,546.00"

    # Context compaction when messages exceed max_context_messages
    test_settings.max_context_messages = 4
    conv_service = ConversationService(test_db, test_settings)
    for i in range(6):
        await test_db.add_message(cid, "user", f"Follow-up question {i}")
        await test_db.add_message(cid, "assistant", f"Follow-up answer {i}")

    full_conv = await test_db.get_conversation(cid)
    assert full_conv is not None
    bounded = conv_service.build_context_messages(full_conv)
    assert bounded[0]["role"] == "system"
    assert "Summary of earlier conversation turns" in bounded[0]["content"]
    assert len(bounded) <= 5  # 1 summary + 4 recent messages

    deleted = await test_db.delete_conversation(cid)
    assert deleted is True
    assert await test_db.get_conversation(cid) is None


def test_financial_calculations_and_chart_extraction():
    """Covers Requirement 12: Financial calculations and Recharts payload generation from real data."""
    assert calculate_percentage_return(100.0, 125.0) == 25.0
    assert calculate_percentage_return(0.0, 100.0) is None
    assert calculate_cagr(100.0, 121.0, 2.0) == 10.0
    assert calculate_moving_average([10.0, 20.0, 30.0, 40.0], 2) == 35.0
    assert calculate_max_drawdown([100.0, 120.0, 90.0, 110.0]) == -25.0

    vol = calculate_annualized_volatility([100.0, 102.0, 101.0, 104.0, 103.0])
    assert vol is not None and vol > 0

    pos = calculate_52w_position(150.0, 100.0, 200.0)
    assert pos["position_in_range_pct"] == 50.0
    assert pos["from_52w_high_pct"] == -25.0
    assert pos["from_52w_low_pct"] == 50.0

    # Chart extraction strictly uses retrieved rows without inventing points
    extracted = extract_charts_and_metrics(
        [
            {
                "server": "nse-bhavcopy",
                "tool_name": "get_stock_history",
                "arguments": {"symbol": "INFY"},
                "data": {
                    "symbol": "INFY",
                    "data": [
                        {"date": "2026-12-01", "open": 1800, "high": 1820, "low": 1790, "close": 1810, "volume": 100000},
                        {"date": "2026-12-02", "open": 1810, "high": 1850, "low": 1805, "close": 1846.2, "volume": 150000},
                    ],
                },
            }
        ]
    )
    assert len(extracted["charts"]) == 2  # price_history + volume
    assert extracted["charts"][0]["chart_type"] == "price_history"
    assert len(extracted["charts"][0]["data"]) == 2
    assert extracted["computed_metrics"][0]["period_return_pct"] == 2.0
