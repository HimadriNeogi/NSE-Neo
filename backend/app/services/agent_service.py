from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Dict, List, Optional

from app.config import Settings
from app.mcp.base_client import MCPClientError
from app.mcp.tool_registry import ToolValidationError
from app.models.database import Database
from app.models.schemas import ServerName, ToolExecutionRecord
from app.services.conversation_service import ConversationService
from app.services.llm_service import LLMRuntimeConfig, LLMService, LLMServiceError
from app.services.market_analysis import extract_charts_and_metrics
from app.services.mcp_manager import MCPManager
from app.services.tool_router import IntelligentToolRouter, RoutingPlan

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """You are **NSE Intelligence**, a senior Indian stock market research assistant connected to the two official National Stock Exchange of India (NSE) MCP servers:
1. `cm-market` (Current Market Data): Live/delayed (~1-3 min) stock quotes, top gainers/losers, live indices, market wrap, SME segment, equity listings, bonds, and data freshness.
2. `nse-bhavcopy` (Historical EOD Data): Up to 5 years of historical OHLCV data, stock/index comparisons, 52-week high/low, historical LTP by date, market breadth, volume analysis, volatility, moving averages, and corporate actions.

CRITICAL GROUNDING & ACCURACY RULES:
- NEVER fabricate, guess, or estimate stock prices, index levels, percentages, volumes, or timestamps.
- Only cite figures returned by the MCP tool outputs or the `[VERIFIED PYTHON CALCULATIONS]` block.
- If a required MCP server is unavailable or a symbol/date returns no data, state that clearly to the user instead of inventing data.
- Clearly distinguish in your answer between:
  1. **Retrieved NSE Data** (with exact dates/timestamps and source server: `cm-market` or `nse-bhavcopy`)
  2. **Calculated Metrics** (derived via Python calculations or tool statistics)
  3. **AI Interpretation / Educational Insights**
- If a stock symbol or date range is ambiguous (e.g., "Tata" could mean TCS, TATAMOTORS, TATASTEEL, etc., or missing symbol), use a symbol search tool (`nse_lookup_symbol` / `search_symbols`) if available or ask the user to clarify.
- When `nse-bhavcopy` returns unadjusted historical prices, note any corporate action (split/bonus) flags if checked or warn that Bhavcopy prices are unadjusted.
- Include a brief educational disclaimer: informational/research only, not SEBI-registered investment advice.
"""


class AgentService:
    """Agentic orchestrator connecting user queries, intelligent MCP routing, tool execution, and streaming LLM output."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        mcp_manager: MCPManager,
        llm_service: LLMService,
        conversation_service: ConversationService,
    ) -> None:
        self.settings = settings
        self.db = db
        self.mcp_manager = mcp_manager
        self.llm_service = llm_service
        self.conversation_service = conversation_service
        self.router = IntelligentToolRouter(mcp_manager.registry)

    async def resolve_llm_config(
        self,
        provider_id: Optional[str] = None,
        model_override: Optional[str] = None,
    ) -> LLMRuntimeConfig:
        row = (
            await self.db.get_provider(provider_id)
            if provider_id
            else await self.db.get_active_provider()
        )
        if not row:
            raise LLMServiceError("No LLM provider configured. Open Settings to configure a provider.")

        pid = row["id"]
        api_key = (row.get("api_key") or "").strip() or self.settings.get_env_key_for_provider(pid)
        return LLMRuntimeConfig(
            provider_id=pid,
            provider_name=row["name"],
            provider_type=row["provider_type"],
            base_url=row["base_url"],
            api_key=api_key,
            model=(model_override or row["model"]).strip(),
            temperature=float(row.get("temperature", 0.2)),
            max_tokens=int(row.get("max_tokens", 4096)),
            supports_native_tools=bool(row.get("supports_native_tools", 1)),
        )

    async def run_chat_stream(
        self,
        message: str,
        conversation_id: Optional[str] = None,
        provider_id: Optional[str] = None,
        model_override: Optional[str] = None,
        save_user_message: bool = True,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Run full agent loop and yield structured SSE event dicts."""
        if len(message) > self.settings.max_request_chars:
            yield {
                "event": "error",
                "data": {"message": f"Message exceeds maximum allowed length ({self.settings.max_request_chars} chars)."},
            }
            return

        try:
            llm_cfg = await self.resolve_llm_config(provider_id, model_override)
        except LLMServiceError as exc:
            yield {"event": "error", "data": {"message": str(exc)}}
            return

        conv = await self.conversation_service.get_or_create_conversation(
            conversation_id=conversation_id,
            first_message=message,
            provider_id=llm_cfg.provider_id,
            model=llm_cfg.model,
        )
        conv_id = conv["id"]

        yield {
            "event": "conversation",
            "data": {"conversation_id": conv_id, "title": conv["title"]},
        }

        if save_user_message:
            user_msg = await self.db.add_message(conv_id, "user", message)
            conv["messages"].append(user_msg)

        # Step 1: Intelligent MCP routing
        statuses = self.mcp_manager.get_statuses()
        connected_map: Dict[ServerName, bool] = {
            "cm-market": statuses["cm-market"].connected,
            "nse-bhavcopy": statuses["nse-bhavcopy"].connected,
        }
        plan = self.router.route(message, connected_servers=connected_map)

        yield {
            "event": "status",
            "data": {"phase": "routing", "message": plan.reason},
        }
        yield {
            "event": "routing",
            "data": {
                "route_mode": plan.route_mode,
                "selected_servers": plan.selected_servers,
                "recommended_tools": plan.recommended_tools,
                "reason": plan.reason,
            },
        }

        # Ensure selected servers attempted connection if initially offline
        server_warnings: List[str] = []
        for srv in plan.selected_servers:
            if not connected_map.get(srv):
                yield {
                    "event": "status",
                    "data": {"phase": "connecting", "message": f"Connecting to {srv}..."},
                }
                try:
                    await self.mcp_manager.reconnect(srv)
                    connected_map[srv] = self.mcp_manager.clients[srv].connected
                except Exception:
                    connected_map[srv] = False
                if not connected_map.get(srv):
                    err = self.mcp_manager.clients[srv].last_error or "Connection unavailable"
                    server_warnings.append(f"NSE MCP server '{srv}' is currently unavailable ({err}).")

        # Refresh tools after potential lazy reconnect
        candidate_tools = self.mcp_manager.registry.to_openai_tools(servers=plan.selected_servers)

        # If all required servers are unreachable and query needed market data, report honestly immediately
        if plan.selected_servers and not any(connected_map.get(s) for s in plan.selected_servers):
            unavailable_msg = (
                "### NSE MCP Server Unavailable\n\n"
                + "\n".join(f"- {w}" for w in server_warnings)
                + "\n\nI cannot retrieve live or historical NSE market data while the required MCP server(s) are unreachable. "
                "Please check your internet connection or click **Reconnect** in the sidebar and try again."
            )
            await self.db.add_message(
                conv_id,
                "assistant",
                unavailable_msg,
                tool_calls=[],
                charts=[],
                metadata={"route_mode": plan.route_mode, "server_unavailable": True},
            )
            yield {"event": "token", "data": {"token": unavailable_msg}}
            yield {"event": "done", "data": {"conversation_id": conv_id, "stopped": False}}
            return

        # Build bounded conversation context + routing guidance
        history_msgs = self.conversation_service.build_context_messages(conv)
        agent_messages = self._build_agent_messages(history_msgs, plan, server_warnings)

        # Step 2: Agentic tool-calling loop with max_tool_calls_per_turn guard
        tool_records: List[ToolExecutionRecord] = []
        raw_tool_results: List[Dict[str, Any]] = []
        seen_calls: set[str] = set()
        direct_answer_from_loop: Optional[str] = None
        max_calls = self.settings.max_tool_calls_per_turn
        calls_executed = 0
        nudged_for_tool_call = False

        for step_idx in range(max_calls + 2):
            if not candidate_tools or calls_executed >= max_calls:
                break

            yield {
                "event": "status",
                "data": {
                    "phase": "thinking",
                    "message": "Planning NSE data retrieval..." if step_idx == 0 else "Analyzing retrieved data...",
                },
            }

            try:
                completion = await self.llm_service.complete_with_tools(
                    llm_cfg,
                    agent_messages,
                    tools=candidate_tools,
                )
            except LLMServiceError as exc:
                yield {"event": "error", "data": {"message": str(exc)}}
                return

            if not completion.tool_calls:
                if (
                    plan.route_mode != "general"
                    and calls_executed == 0
                    and not _looks_like_clarification_only(completion.content)
                ):
                    if not nudged_for_tool_call:
                        nudged_for_tool_call = True
                        logger.warning(
                            "Model '%s' attempted ungrounded response with 0 tool calls; nudging for MCP tool execution.",
                            llm_cfg.model,
                        )
                        agent_messages.append(
                            {
                                "role": "system",
                                "content": (
                                    "REJECTED: You attempted to answer an NSE market query WITHOUT calling any MCP tool. "
                                    "Any prices, index levels, percentages, or dates from memory are outdated or fabricated. "
                                    "Call the appropriate NSE MCP tool(s) right now before writing any answer."
                                ),
                            }
                        )
                        continue
                    direct_answer_from_loop = (
                        "### Unable to Verify Market Data\n\n"
                        "The active LLM model did not invoke any NSE MCP tool ("
                        + ", ".join(f"`{s}`" for s in plan.selected_servers)
                        + "), so the ungrounded response was blocked to prevent fabricated or outdated market figures.\n\n"
                        "Please click **Regenerate** or switch to a tool-capable model in **LLM & API Settings**."
                    )
                    break

                direct_answer_from_loop = completion.content
                break

            # Record assistant tool-call turn in working messages
            assistant_tool_payload = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                }
                for tc in completion.tool_calls
            ]
            if not completion.used_fallback_protocol:
                agent_messages.append(
                    {
                        "role": "assistant",
                        "content": completion.content or "",
                        "tool_calls": assistant_tool_payload,
                    }
                )
            else:
                agent_messages.append(
                    {
                        "role": "assistant",
                        "content": "\n".join(
                            json.dumps({"action": "call_tool", "tool": tc.name, "arguments": tc.arguments})
                            for tc in completion.tool_calls
                        ),
                    }
                )

            for tc in completion.tool_calls:
                if calls_executed >= max_calls:
                    break

                dedupe_key = f"{tc.name}:{json.dumps(tc.arguments, sort_keys=True)}"
                tool_info = self.mcp_manager.registry.find_tool(tc.name)
                server_label: ServerName = tool_info.server if tool_info else (plan.selected_servers[0] if plan.selected_servers else "cm-market")
                record_id = str(uuid.uuid4())
                now_iso = datetime.now(timezone.utc).isoformat()

                if dedupe_key in seen_calls:
                    tool_output_str = json.dumps({"note": "Already executed with identical arguments earlier in this turn."})
                    if not completion.used_fallback_protocol:
                        agent_messages.append({"role": "tool", "tool_call_id": tc.id, "content": tool_output_str})
                    else:
                        agent_messages.append({"role": "user", "content": f"Tool {tc.name} already called; use existing result."})
                    continue

                seen_calls.add(dedupe_key)
                calls_executed += 1

                running_record = ToolExecutionRecord(
                    id=record_id,
                    server=server_label,
                    tool_name=tc.name,
                    arguments=tc.arguments,
                    status="running",
                    summary=f"Calling {tc.name} on {server_label}...",
                    timestamp=now_iso,
                )
                yield {"event": "tool_start", "data": running_record.model_dump()}

                try:
                    res = await self.mcp_manager.call_tool(tc.name, tc.arguments)
                    data = res.get("data")
                    raw_tool_results.append(res)
                    summary = _summarize_tool_output(tc.name, data)
                    done_record = ToolExecutionRecord(
                        id=record_id,
                        server=res["server"],
                        tool_name=tc.name,
                        arguments=res["arguments"],
                        status="success",
                        summary=summary,
                        raw_preview=_trim_preview(data),
                        duration_ms=res.get("duration_ms"),
                        timestamp=now_iso,
                    )
                    tool_output_str = _compact_json_for_llm(data)
                except (ToolValidationError, MCPClientError) as exc:
                    done_record = ToolExecutionRecord(
                        id=record_id,
                        server=server_label,
                        tool_name=tc.name,
                        arguments=tc.arguments,
                        status="blocked" if isinstance(exc, ToolValidationError) else "error",
                        summary=f"Tool call failed: {exc}",
                        error=str(exc),
                        timestamp=now_iso,
                    )
                    tool_output_str = json.dumps({"error": str(exc)})

                tool_records.append(done_record)
                yield {"event": "tool_result", "data": done_record.model_dump()}

                if not completion.used_fallback_protocol:
                    agent_messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": tool_output_str,
                        }
                    )
                else:
                    agent_messages.append(
                        {
                            "role": "user",
                            "content": f"[TOOL RESULT: {done_record.server}/{tc.name}]\n{tool_output_str}\nNow continue or provide the final Markdown answer.",
                        }
                    )

        # Step 3: Deterministic Python analysis & Recharts payload extraction
        analysis = extract_charts_and_metrics(raw_tool_results)
        charts = analysis["charts"]
        computed_metrics = analysis["computed_metrics"]

        if charts:
            yield {"event": "charts", "data": {"charts": charts}}

        # Step 4: Final response synthesis (streamed)
        yield {
            "event": "status",
            "data": {"phase": "synthesizing", "message": "Analyzing results and formatting response..."},
        }

        final_chunks: List[str] = []
        if direct_answer_from_loop and not raw_tool_results:
            # No tools were needed (e.g., greeting or clarification question) — stream or emit directly
            final_chunks.append(direct_answer_from_loop)
            yield {"event": "token", "data": {"token": direct_answer_from_loop}}
        else:
            synthesis_messages = list(agent_messages)
            if computed_metrics:
                synthesis_messages.append(
                    {
                        "role": "system",
                        "content": (
                            "[VERIFIED PYTHON CALCULATIONS]\n"
                            + json.dumps(computed_metrics, indent=2)
                            + "\nUse these verified calculations alongside the retrieved NSE MCP outputs. "
                            "Clearly separate Retrieved Data, Calculated Metrics, and AI Interpretation."
                        ),
                    }
                )
            if calls_executed >= max_calls:
                synthesis_messages.append(
                    {
                        "role": "system",
                        "content": "Maximum tool calls for this turn reached. Synthesize the best grounded answer using only the data retrieved so far, and explicitly note any gaps.",
                    }
                )

            try:
                async for token in self.llm_service.stream_completion(llm_cfg, synthesis_messages):
                    final_chunks.append(token)
                    yield {"event": "token", "data": {"token": token}}
            except LLMServiceError as exc:
                if direct_answer_from_loop:
                    final_chunks.append(direct_answer_from_loop)
                    yield {"event": "token", "data": {"token": direct_answer_from_loop}}
                else:
                    yield {"event": "error", "data": {"message": str(exc)}}
                    return

        full_text = "".join(final_chunks).strip()
        if not full_text:
            full_text = "No response text was generated by the model."

        await self.db.add_message(
            conv_id,
            "assistant",
            full_text,
            tool_calls=[r.model_dump() for r in tool_records],
            charts=charts,
            metadata={
                "route_mode": plan.route_mode,
                "selected_servers": plan.selected_servers,
                "provider_id": llm_cfg.provider_id,
                "model": llm_cfg.model,
                "computed_metrics": computed_metrics,
            },
        )
        await self.conversation_service.refresh_summary_if_needed(conv_id)

        yield {
            "event": "done",
            "data": {
                "conversation_id": conv_id,
                "tool_count": len(tool_records),
                "chart_count": len(charts),
            },
        }

    def _build_agent_messages(
        self,
        history_msgs: List[Dict[str, str]],
        plan: RoutingPlan,
        server_warnings: List[str],
    ) -> List[Dict[str, Any]]:
        routing_context = (
            f"ROUTING PLAN:\n"
            f"- Mode: {plan.route_mode}\n"
            f"- Active MCP server(s): {', '.join(plan.selected_servers) if plan.selected_servers else 'none'}\n"
            f"- Recommended discovered tools: {', '.join(plan.recommended_tools) if plan.recommended_tools else 'none'}\n"
            f"- Prefer the minimum number of MCP calls needed."
        )
        if server_warnings:
            routing_context += "\n- SERVER WARNINGS:\n  " + "\n  ".join(server_warnings)

        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": routing_context},
            *history_msgs,
        ]


def _summarize_tool_output(tool_name: str, data: Any) -> str:
    if not isinstance(data, dict):
        return f"Completed {tool_name}"
    if "stock" in data and isinstance(data["stock"], dict):
        s = data["stock"]
        return f"{s.get('symbol', '')}: LTP ₹{s.get('lastTradedPrice', 'N/A')} ({s.get('perChange', 'N/A')}%)"
    if "52w_high" in data and "52w_low" in data:
        return f"{data.get('symbol', '')}: 52W High ₹{data.get('52w_high')} / Low ₹{data.get('52w_low')}"
    if "advances" in data and "declines" in data:
        return f"Breadth ({data.get('date', '')}): {data['advances']} Adv / {data['declines']} Dec (A/D {data.get('ad_ratio')})"
    if "gainers" in data or "losers" in data:
        g_cnt = len(data.get("gainers") or [])
        l_cnt = len(data.get("losers") or [])
        return f"Retrieved {g_cnt} gainers and {l_cnt} losers"
    for key in ("data", "history", "prices", "records", "stocks", "results"):
        if isinstance(data.get(key), list):
            return f"Retrieved {len(data[key])} records from {tool_name}"
    return f"Completed {tool_name}"


def _trim_preview(data: Any, max_chars: int = 1800) -> Any:
    try:
        serialized = json.dumps(data, default=str)
        if len(serialized) <= max_chars:
            return data
        return {"preview": serialized[:max_chars] + "...(truncated)"}
    except Exception:
        return str(data)[:max_chars]


def _compact_json_for_llm(data: Any, max_chars: int = 14000) -> str:
    serialized = json.dumps(data, default=str)
    if len(serialized) <= max_chars:
        return serialized
    # If a large OHLCV list was returned, keep head, tail, and metadata so LLM doesn't overflow
    if isinstance(data, dict):
        trimmed = {}
        for k, v in data.items():
            if isinstance(v, list) and len(v) > 30:
                trimmed[k] = v[:10] + [{"_omitted_middle_rows": len(v) - 20}] + v[-10:]
            else:
                trimmed[k] = v
        out = json.dumps(trimmed, default=str)
        if len(out) <= max_chars:
            return out
    return serialized[:max_chars] + "...(truncated)"


def _looks_like_clarification_only(text: str) -> bool:
    """Allow direct non-tool responses only when asking the user a clarification without market figures."""
    if not text:
        return False
    stripped = text.strip()
    if "|" in stripped or "₹" in stripped:
        return False
    # Reject responses containing multi-digit prices, decimals, or dates (e.g. 24,641.45 or 2025-08-14)
    if re.search(r"\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\b", stripped) or re.search(r"\b\d+\.\d+\b", stripped):
        return False
    if re.search(r"\b20\d{2}-\d{2}-\d{2}\b", stripped):
        return False
    return "?" in stripped
