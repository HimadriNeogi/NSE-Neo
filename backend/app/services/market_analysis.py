from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from app.models.schemas import ChartPayload
from app.utils.calculations import (
    calculate_52w_position,
    calculate_annualized_volatility,
    calculate_max_drawdown,
    calculate_percentage_return,
    normalize_to_base_100,
)


def extract_charts_and_metrics(tool_results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Build Recharts-ready ChartPayload objects and deterministic Python calculations
    strictly from actual retrieved MCP tool responses. Never fabricates data points.
    """
    charts: List[ChartPayload] = []
    computed_metrics: List[Dict[str, Any]] = []

    # Aggregate multi-chunk get_stock_history calls per symbol
    history_by_symbol: Dict[str, List[Dict[str, Any]]] = {}
    history_timestamps: Dict[str, str] = {}

    for item in tool_results:
        tool_name = item.get("tool_name", "")
        server = item.get("server", "")
        args = item.get("arguments", {}) or {}
        data = item.get("data")
        if not isinstance(data, dict):
            continue

        # 1. Historical OHLCV (`get_stock_history` or `get_index_history`)
        if tool_name in {"get_stock_history", "get_index_history"}:
            rows = _find_history_rows(data)
            entity = str(
                data.get("symbol")
                or data.get("indexName")
                or args.get("symbol")
                or args.get("indexName")
                or "Instrument"
            )
            if rows:
                history_by_symbol.setdefault(entity, []).extend(rows)
                history_timestamps[entity] = str(data.get("to_date") or data.get("date") or rows[-1].get("date") or "")

        # 2. Stock / Index comparison (`compare_stocks` or `compare_indices`)
        elif tool_name in {"compare_stocks", "compare_indices"}:
            comp_rows = _extract_comparison_rows(data)
            if comp_rows:
                base_date = data.get("base_date") or data.get("from_date") or ""
                end_date = data.get("date") or data.get("to_date") or ""
                charts.append(
                    ChartPayload(
                        id=str(uuid.uuid4()),
                        chart_type="comparison",
                        title="Percentage Return Comparison",
                        subtitle=f"Measured across {len(comp_rows)} instruments",
                        unit="% Return",
                        date_range=f"{base_date} to {end_date}".strip(" to"),
                        data_timestamp=str(end_date or ""),
                        source_server=server,
                        series_keys=["return_pct"],
                        data=comp_rows,
                        meta={"max_drawdown_included": any("max_drawdown_pct" in r for r in comp_rows)},
                    )
                )

        # 3. Price performance horizons (`get_price_performance` / `get_index_performance`)
        elif tool_name in {"get_price_performance", "get_index_performance"}:
            perf_rows = _extract_performance_rows(data)
            entity = str(data.get("symbol") or data.get("indexName") or args.get("symbol") or args.get("indexName") or "")
            if perf_rows:
                charts.append(
                    ChartPayload(
                        id=str(uuid.uuid4()),
                        chart_type="comparison",
                        title=f"{entity} — Multi-Horizon Returns",
                        unit="% Return",
                        data_timestamp=str(data.get("date") or ""),
                        source_server=server,
                        series_keys=["return_pct"],
                        data=perf_rows,
                    )
                )

        # 4. Market Breadth (`get_market_breadth`)
        elif tool_name == "get_market_breadth" and "advances" in data and "declines" in data:
            adv = int(data.get("advances") or 0)
            dec = int(data.get("declines") or 0)
            unc = int(data.get("unchanged") or 0)
            charts.append(
                ChartPayload(
                    id=str(uuid.uuid4()),
                    chart_type="market_breadth",
                    title="NSE Market Breadth (Advances vs Declines)",
                    subtitle=f"A/D Ratio: {data.get('ad_ratio', 'N/A')} | Total Stocks: {data.get('total_stocks', adv + dec + unc)}",
                    unit="Stocks",
                    data_timestamp=str(data.get("date") or ""),
                    source_server=server,
                    series_keys=["count"],
                    data=[
                        {"category": "Advances", "count": adv, "fill": "#10b981"},
                        {"category": "Declines", "count": dec, "fill": "#ef4444"},
                        {"category": "Unchanged", "count": unc, "fill": "#64748b"},
                    ],
                    meta={"ad_ratio": data.get("ad_ratio"), "total_volume": data.get("total_volume")},
                )
            )

        # 5. 52-Week High/Low (`get_52_week_high_low` or `cm_get_stock_quote`)
        elif tool_name == "get_52_week_high_low" and "52w_high" in data and "52w_low" in data:
            high = _to_float(data.get("52w_high"))
            low = _to_float(data.get("52w_low"))
            curr = _to_float(data.get("last_close"))
            symbol = str(data.get("symbol") or args.get("symbol") or "")
            if high is not None and low is not None and curr is not None:
                pos = calculate_52w_position(curr, low, high)
                charts.append(
                    ChartPayload(
                        id=str(uuid.uuid4()),
                        chart_type="fifty_two_week",
                        title=f"{symbol} — 52-Week Range Indicator",
                        unit="INR (₹)",
                        data_timestamp=str(data.get("52w_high_date") or ""),
                        source_server=server,
                        series_keys=["value"],
                        data=[
                            {
                                "symbol": symbol,
                                "low_52w": low,
                                "current": curr,
                                "high_52w": high,
                                "low_date": data.get("52w_low_date"),
                                "high_date": data.get("52w_high_date"),
                                **pos,
                            }
                        ],
                    )
                )

        elif tool_name == "cm_get_index_quote" and isinstance(data.get("index"), dict):
            idx_obj = data["index"]
            high = _to_float(idx_obj.get("yearHigh"))
            low = _to_float(idx_obj.get("yearLow"))
            curr = _to_float(idx_obj.get("last"))
            idx_name = str(idx_obj.get("indexName") or args.get("indexName") or "")
            if high and low and curr:
                pos = calculate_52w_position(curr, low, high)
                charts.append(
                    ChartPayload(
                        id=str(uuid.uuid4()),
                        chart_type="fifty_two_week",
                        title=f"{idx_name} — Live Level vs 52-Week Range",
                        unit="Index Points",
                        data_timestamp=str(data.get("nseTimestamp") or idx_obj.get("timeVal") or data.get("updatedAt") or ""),
                        source_server=server,
                        series_keys=["value"],
                        data=[
                            {
                                "symbol": idx_name,
                                "low_52w": low,
                                "current": curr,
                                "high_52w": high,
                                "change": idx_obj.get("change"),
                                "per_change": idx_obj.get("percChange"),
                                **pos,
                            }
                        ],
                    )
                )

        elif tool_name == "cm_get_stock_quote" and isinstance(data.get("stock"), dict):
            stk = data["stock"]
            high = _to_float(stk.get("fiftyTwoWeekHigh"))
            low = _to_float(stk.get("fiftyTwoWeekLow"))
            curr = _to_float(stk.get("lastTradedPrice"))
            symbol = str(stk.get("symbol") or args.get("symbol") or "")
            if high and low and curr:
                pos = calculate_52w_position(curr, low, high)
                charts.append(
                    ChartPayload(
                        id=str(uuid.uuid4()),
                        chart_type="fifty_two_week",
                        title=f"{symbol} — Live Price vs 52-Week Range",
                        unit="INR (₹)",
                        data_timestamp=str(stk.get("latestTimestamp") or data.get("updatedAt") or ""),
                        source_server=server,
                        series_keys=["value"],
                        data=[
                            {
                                "symbol": symbol,
                                "low_52w": low,
                                "current": curr,
                                "high_52w": high,
                                "change": stk.get("change"),
                                "per_change": stk.get("perChange"),
                                **pos,
                            }
                        ],
                    )
                )

        # 6. Gainers & Losers (`nse_get_market_movers`, `nse_get_gainers`, `nse_get_losers`, `get_top_movers`)
        elif tool_name in {"nse_get_market_movers", "nse_get_gainers", "nse_get_losers", "get_top_movers"}:
            movers_chart = _extract_movers_chart(tool_name, server, data)
            if movers_chart:
                charts.append(movers_chart)

        # 7. Top Volume (`get_top_by_volume`)
        elif tool_name == "get_top_by_volume":
            rows = _find_list_payload(data, ("stocks", "data", "results", "top_stocks"))
            if rows:
                chart_rows = []
                for r in rows[:20]:
                    if isinstance(r, dict) and r.get("symbol"):
                        chart_rows.append(
                            {
                                "date": str(r["symbol"]),
                                "volume": _to_float(r.get("volume") or r.get("tradedQty") or r.get("value")) or 0,
                                "close": _to_float(r.get("close") or r.get("ltp")),
                            }
                        )
                if chart_rows:
                    charts.append(
                        ChartPayload(
                            id=str(uuid.uuid4()),
                            chart_type="volume",
                            title="Top Stocks by Trading Volume / Value",
                            unit="Shares / Value",
                            data_timestamp=str(data.get("date") or ""),
                            source_server=server,
                            series_keys=["volume"],
                            data=chart_rows,
                        )
                    )

    # Materialize combined history charts & Python calculations
    for entity, raw_rows in history_by_symbol.items():
        deduped = _dedupe_and_sort_ohlcv(raw_rows)
        if not deduped:
            continue
        closes = [r["close"] for r in deduped if r.get("close") is not None]
        date_range = f"{deduped[0]['date']} to {deduped[-1]['date']}"
        ts = history_timestamps.get(entity) or deduped[-1]["date"]

        if len(closes) >= 2:
            ret_pct = calculate_percentage_return(closes[0], closes[-1])
            vol_pct = calculate_annualized_volatility(closes)
            max_dd = calculate_max_drawdown(closes)
            computed_metrics.append(
                {
                    "instrument": entity,
                    "date_range": date_range,
                    "observations": len(deduped),
                    "start_close": closes[0],
                    "end_close": closes[-1],
                    "period_return_pct": ret_pct,
                    "annualized_volatility_pct": vol_pct,
                    "max_drawdown_pct": max_dd,
                }
            )

        charts.append(
            ChartPayload(
                id=str(uuid.uuid4()),
                chart_type="price_history",
                title=f"{entity} — Historical Closing Price",
                subtitle=f"{len(deduped)} trading sessions",
                unit="INR (₹)" if not entity.upper().startswith("NIFTY") else "Index Points",
                date_range=date_range,
                data_timestamp=ts,
                source_server="nse-bhavcopy",
                series_keys=["close"],
                data=deduped,
            )
        )

        if any(r.get("volume") is not None and r["volume"] > 0 for r in deduped):
            charts.append(
                ChartPayload(
                    id=str(uuid.uuid4()),
                    chart_type="volume",
                    title=f"{entity} — Trading Volume",
                    subtitle=f"{len(deduped)} trading sessions",
                    unit="Shares",
                    date_range=date_range,
                    data_timestamp=ts,
                    source_server="nse-bhavcopy",
                    series_keys=["volume"],
                    data=deduped,
                )
            )

    # If multiple entities had history fetched in the same turn, add a normalized % return comparison chart
    if len(history_by_symbol) >= 2:
        merged_by_date: Dict[str, Dict[str, Any]] = {}
        keys: List[str] = []
        for entity, raw_rows in history_by_symbol.items():
            deduped = _dedupe_and_sort_ohlcv(raw_rows)
            norm = normalize_to_base_100(deduped, "close")
            if not norm:
                continue
            keys.append(entity)
            for row in norm:
                d = row["date"]
                merged_by_date.setdefault(d, {"date": d})[entity] = row["return_pct"]
        if len(keys) >= 2 and merged_by_date:
            merged_list = [merged_by_date[d] for d in sorted(merged_by_date.keys())]
            charts.append(
                ChartPayload(
                    id=str(uuid.uuid4()),
                    chart_type="comparison",
                    title="Cumulative % Return Comparison",
                    subtitle="Normalized from start of retrieved series",
                    unit="% Return",
                    date_range=f"{merged_list[0]['date']} to {merged_list[-1]['date']}",
                    data_timestamp=merged_list[-1]["date"],
                    source_server="nse-bhavcopy",
                    series_keys=keys,
                    data=merged_list,
                )
            )

    return {
        "charts": [c.model_dump() for c in charts],
        "computed_metrics": computed_metrics,
    }


def _find_history_rows(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    candidates = _find_list_payload(data, ("data", "history", "prices", "records", "ohlcv"))
    rows: List[Dict[str, Any]] = []
    for item in candidates:
        if not isinstance(item, dict):
            continue
        d = item.get("date") or item.get("tradeDate") or item.get("timestamp")
        close = _to_float(item.get("close") or item.get("closePrice") or item.get("ltp"))
        if not d or close is None:
            continue
        rows.append(
            {
                "date": str(d)[:10],
                "open": _to_float(item.get("open") or item.get("openPrice")),
                "high": _to_float(item.get("high") or item.get("highPrice")),
                "low": _to_float(item.get("low") or item.get("lowPrice")),
                "close": close,
                "volume": _to_float(item.get("volume") or item.get("totTrdQty") or item.get("tradedQuantity")) or 0.0,
            }
        )
    return rows


def _dedupe_and_sort_ohlcv(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_date: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        by_date[row["date"]] = row
    return [by_date[d] for d in sorted(by_date.keys())]


def _extract_comparison_rows(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    candidates = _find_list_payload(data, ("comparison", "stocks", "indices", "ranked", "results", "data"))
    out: List[Dict[str, Any]] = []
    for item in candidates:
        if not isinstance(item, dict):
            continue
        name = item.get("symbol") or item.get("indexName") or item.get("name")
        ret = _to_float(item.get("return_pct") or item.get("returnPct") or item.get("pct_change"))
        if name and ret is not None:
            row = {"name": str(name), "return_pct": ret}
            dd = _to_float(item.get("max_drawdown_pct") or item.get("maxDrawdownPct"))
            if dd is not None:
                row["max_drawdown_pct"] = dd
            out.append(row)
    return out


def _extract_performance_rows(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    horizons = data.get("performance") or data.get("horizons") or data.get("returns")
    if isinstance(horizons, dict):
        for label, info in horizons.items():
            if isinstance(info, dict):
                ret = _to_float(info.get("return_pct") or info.get("returnPct") or info.get("changePct"))
                if ret is not None:
                    out.append({"name": str(label), "return_pct": ret})
            else:
                ret = _to_float(info)
                if ret is not None:
                    out.append({"name": str(label), "return_pct": ret})
    elif isinstance(horizons, list):
        for item in horizons:
            if isinstance(item, dict):
                label = item.get("period") or item.get("horizon")
                ret = _to_float(item.get("return_pct") or item.get("returnPct"))
                if label and ret is not None:
                    out.append({"name": str(label), "return_pct": ret})
    return out


def _extract_movers_chart(tool_name: str, server: str, data: Dict[str, Any]) -> Optional[ChartPayload]:
    gainers = data.get("gainers") if isinstance(data.get("gainers"), list) else []
    losers = data.get("losers") if isinstance(data.get("losers"), list) else []
    if not gainers and not losers and isinstance(data.get("stocks"), list):
        if "loser" in tool_name or data.get("direction") == "loss":
            losers = data["stocks"]
        else:
            gainers = data["stocks"]
    if not gainers and not losers:
        return None

    rows: List[Dict[str, Any]] = []
    for g in gainers[:15]:
        if isinstance(g, dict):
            rows.append({**g, "_direction": "gainer"})
    for l in losers[:15]:
        if isinstance(l, dict):
            rows.append({**l, "_direction": "loser"})

    ts = str(
        data.get("gainersUpdatedAt")
        or data.get("losersUpdatedAt")
        or data.get("date")
        or ""
    )
    segment = data.get("segment") or data.get("indexName") or "NSE"
    return ChartPayload(
        id=str(uuid.uuid4()),
        chart_type="movers_table",
        title=f"NSE Market Movers ({segment})",
        subtitle=f"{len(gainers)} gainers, {len(losers)} losers",
        unit="INR (₹) / %",
        data_timestamp=ts,
        source_server=server,
        series_keys=["gainers", "losers"],
        data=rows,
    )


def _find_list_payload(data: Dict[str, Any], keys: tuple[str, ...]) -> List[Any]:
    for key in keys:
        val = data.get(key)
        if isinstance(val, list):
            return val
    return []


def _to_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None
