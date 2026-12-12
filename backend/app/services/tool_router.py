from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from app.mcp.tool_registry import ToolRegistry
from app.models.schemas import MCPToolInfo, ServerName


@dataclass
class RoutingPlan:
    route_mode: str  # "current" | "historical" | "mixed" | "general"
    selected_servers: List[ServerName]
    reason: str
    recommended_tools: List[str] = field(default_factory=list)
    openai_tools: List[Dict] = field(default_factory=list)


_CURRENT_PATTERNS = [
    r"\b(current|today|today's|live|now|latest|intraday|right now|at the moment)\b",
    r"\b(market status|market wrap|open bell|closing bell|data status|freshness)\b",
    r"\b(sme|bond|bonds|debt|call auction|equity listing)\b",
    r"\b(top gainers today|top losers today|today'?s gainers|today'?s losers|market movers)\b",
    r"\b(quote|ltp)\b",
]

_HISTORICAL_PATTERNS = [
    r"\b(historical|history|bhavcopy|ohlcv|past|last \d+ (day|days|week|weeks|month|months|year|years))\b",
    r"\b(\d+[- ]?(year|yr|years|month|months|week|weeks|day|days))\b",
    r"\b(one|two|three|four|five|1|2|3|4|5)\s+(year|years|month|months)\b",
    r"\b(compare|comparison|vs\.?|versus|outperform|correlation|beta|drawdown)\b",
    r"\b(52[- ]?week|52w|moving average|sma|ema|volatility|volume analysis|unusual.*volume|volume spike)\b",
    r"\b(market breadth|advance[s]?|decline[s]?|a/d ratio|market mood|valuation|p/e|p/b)\b",
    r"\b(corporate action|split|bonus|dividend|ex-date)\b",
    r"\b(on \d{1,2}\s+[a-z]+\s+\d{4}|on \d{4}-\d{2}-\d{2}|in (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{4}|closing price on|closed on)\b",
    r"\b(202[0-6]|201\d)\b",
    r"\b(performance|trend|trends|returns?)\b",
]

_MIXED_PATTERNS = [
    r"\b(near (their )?52[- ]?week.*current|52[- ]?week.*today|today.*historical|current.*historical)\b",
    r"\b(unusual.*volume.*latest|historical.*latest quote|compare today'?s .* with .* historical)\b",
]

_NON_MARKET_PATTERNS = [
    r"^(hi|hello|hey|thanks|thank you|ok|okay|good morning|good evening)[!.\s]*$",
]


class IntelligentToolRouter:
    """Routes natural-language queries to the minimum required NSE MCP server(s) and discovered tools."""

    def __init__(self, registry: ToolRegistry) -> None:
        self.registry = registry

    def route(
        self,
        query: str,
        connected_servers: Optional[Dict[ServerName, bool]] = None,
    ) -> RoutingPlan:
        text = (query or "").strip()
        lower = text.lower()

        if any(re.match(p, lower) for p in _NON_MARKET_PATTERNS):
            return RoutingPlan(
                route_mode="general",
                selected_servers=[],
                reason="Conversational greeting/acknowledgement; no NSE MCP query needed.",
                recommended_tools=[],
                openai_tools=[],
            )

        current_score = sum(1 for p in _CURRENT_PATTERNS if re.search(p, lower))
        historical_score = sum(1 for p in _HISTORICAL_PATTERNS if re.search(p, lower))
        mixed_explicit = any(re.search(p, lower) for p in _MIXED_PATTERNS)

        # Specific disambiguations:
        # "What was X's closing price on <date>?" -> historical even if it mentions "price"
        if re.search(r"\b(was|closed|closing price on|on \d{4}-\d{2}-\d{2}|on \d{1,2}\s+[a-z]+\s+\d{4})\b", lower):
            if "today" not in lower and "live" not in lower and "current" not in lower:
                current_score = max(0, current_score - 1)
                historical_score += 2

        # "latest quotes" paired with historical concepts -> mixed
        if re.search(r"\b(latest quote|current price|current quotes|today'?s price)\b", lower) and historical_score > 0:
            mixed_explicit = True

        # Determine server selection minimizing unnecessary MCP calls
        if mixed_explicit or (current_score > 0 and historical_score > 0):
            # Guard against false mixed when query is clearly just current top gainers or current price
            if current_score >= 2 and historical_score == 1 and re.search(r"\b(today|live|current)\b", lower) and not re.search(
                r"\b(historical|52|volume analysis|compare|year|month|trend|performance|closing price on)\b", lower
            ):
                route_mode = "current"
                selected: List[ServerName] = ["cm-market"]
                reason = "Current market query routed exclusively to cm-market."
            else:
                route_mode = "mixed"
                selected = ["cm-market", "nse-bhavcopy"]
                reason = "Query combines live/current market data with historical analysis; routing to both cm-market and nse-bhavcopy."
        elif historical_score > 0:
            route_mode = "historical"
            selected = ["nse-bhavcopy"]
            reason = "Historical EOD/trend/comparison query routed exclusively to nse-bhavcopy."
        elif current_score > 0:
            route_mode = "current"
            selected = ["cm-market"]
            reason = "Current market query routed exclusively to cm-market."
        else:
            # Ambiguous stock/index mention without clear time qualifier: default to cm-market + search fallback
            # unless user asks about multi-stock or analytical concepts.
            route_mode = "current"
            selected = ["cm-market"]
            reason = "Defaulting to cm-market for live stock/index lookup (minimum calls)."

        # Respect server availability if known
        if connected_servers is not None:
            available = [s for s in selected if connected_servers.get(s, True)]
            if not available and any(connected_servers.values()):
                # Do not silently route to the wrong server, keep selected so agent can report unavailability accurately
                pass

        recommended = self._rank_discovered_tools(lower, selected)
        openai_tools = self.registry.to_openai_tools(servers=selected)

        return RoutingPlan(
            route_mode=route_mode,
            selected_servers=selected,
            reason=reason,
            recommended_tools=recommended,
            openai_tools=openai_tools,
        )

    def _rank_discovered_tools(self, query_lower: str, servers: List[ServerName]) -> List[str]:
        """Dynamically score discovered tools by matching query intent against name & description."""
        tokens = set(re.findall(r"[a-z0-9]{2,}", query_lower))
        scored: List[Tuple[float, str]] = []

        for srv in servers:
            for tool in self.registry.get_server_tools(srv, include_restricted=False):
                score = _score_tool(query_lower, tokens, tool)
                if score > 0:
                    scored.append((score, tool.name))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [name for _, name in scored[:8]]


def _score_tool(query_lower: str, tokens: set[str], tool: MCPToolInfo) -> float:
    name_l = tool.name.lower()
    desc_l = (tool.description or "").lower()
    score = 0.0

    # Token overlap with tool name (weighted higher) and description
    name_parts = set(name_l.split("_"))
    score += 2.5 * len(tokens.intersection(name_parts))

    desc_words = set(re.findall(r"[a-z0-9]{3,}", desc_l))
    score += 0.4 * len(tokens.intersection(desc_words))

    # Intent boosts based on discovered tool capabilities
    if any(k in query_lower for k in ("price", "quote", "ltp", "trading at")) and "stock_quote" in name_l:
        score += 6.0
    if any(k in query_lower for k in ("gainer", "loser", "movers")) and "market_movers" in name_l:
        score += 7.0
    if "gainer" in query_lower and ("gainer" in name_l or "movers" in name_l):
        score += 4.0
    if "loser" in query_lower and ("loser" in name_l or "movers" in name_l):
        score += 4.0
    if any(k in query_lower for k in ("market status", "freshness", "data status")) and "status" in name_l:
        score += 6.0
    if any(k in query_lower for k in ("market wrap", "market summary", "how is the market")) and "market_wrap" in name_l:
        score += 6.0
    if "sme" in query_lower and "sme" in name_l:
        score += 7.0
    if any(k in query_lower for k in ("bond", "debt")) and "bond" in name_l:
        score += 7.0
    if "index" in query_lower or "nifty" in query_lower or "sensex" in query_lower or "vix" in query_lower:
        if "index" in name_l or "indices" in name_l:
            score += 5.0
    if any(k in query_lower for k in ("history", "historical", "ohlcv", "year", "years", "months")) and "stock_history" in name_l:
        score += 6.0
    if any(k in query_lower for k in ("compare", "comparison", "versus", "vs")) and "compare_stocks" in name_l:
        score += 7.0
    if any(k in query_lower for k in ("52", "52-week", "52w")) and "52_week" in name_l:
        score += 7.0
    if any(k in query_lower for k in ("closing price on", "ltp on", "price on", "closed on")) and "ltp_by_date" in name_l:
        score += 7.0
    if "volume" in query_lower and ("volume" in name_l):
        score += 6.0
    if any(k in query_lower for k in ("breadth", "advance", "decline")) and "breadth" in name_l:
        score += 7.0
    if "performance" in query_lower and "performance" in name_l:
        score += 6.0
    if any(k in query_lower for k in ("moving average", "sma")) and "moving_average" in name_l:
        score += 7.0
    if "volatility" in query_lower and "volatility" in name_l:
        score += 7.0

    return score
