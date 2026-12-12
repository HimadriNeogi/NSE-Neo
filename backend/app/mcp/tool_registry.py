from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

import jsonschema

from app.models.schemas import MCPToolInfo, ServerName


# Tools on NSE MCP servers that mutate server state or perform admin operations.
# Per security policy, all autonomous NSE integrations remain strictly read-only.
RESTRICTED_ADMIN_TOOLS = {"force_gc"}


class ToolValidationError(ValueError):
    """Raised when tool arguments fail discovered JSON Schema validation."""


class ToolRegistry:
    """Maintains separate discovered tool registries for each NSE MCP server."""

    def __init__(self) -> None:
        self._registries: Dict[ServerName, Dict[str, MCPToolInfo]] = {
            "cm-market": {},
            "nse-bhavcopy": {},
        }

    def set_server_tools(self, server: ServerName, tools: List[MCPToolInfo]) -> None:
        self._registries[server] = {t.name: t for t in tools}

    def clear_server(self, server: ServerName) -> None:
        self._registries[server] = {}

    def get_server_tools(self, server: ServerName, include_restricted: bool = False) -> List[MCPToolInfo]:
        tools = list(self._registries[server].values())
        if not include_restricted:
            tools = [t for t in tools if t.read_only]
        return tools

    def get_all_tools(self, include_restricted: bool = False) -> List[MCPToolInfo]:
        return self.get_server_tools("cm-market", include_restricted) + self.get_server_tools(
            "nse-bhavcopy", include_restricted
        )

    def find_tool(self, tool_name: str, preferred_server: Optional[ServerName] = None) -> Optional[MCPToolInfo]:
        if preferred_server and tool_name in self._registries[preferred_server]:
            return self._registries[preferred_server][tool_name]
        for srv in ("cm-market", "nse-bhavcopy"):
            if tool_name in self._registries[srv]:  # type: ignore[index]
                return self._registries[srv][tool_name]  # type: ignore[index]
        return None

    def is_read_only(self, server: ServerName, tool_name: str) -> bool:
        tool = self._registries[server].get(tool_name)
        if not tool:
            return False
        return tool.read_only

    def to_openai_tools(self, servers: Optional[List[ServerName]] = None, tool_names: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """Format discovered read-only tools as OpenAI function-calling specifications."""
        target_servers = servers or ["cm-market", "nse-bhavcopy"]
        specs: List[Dict[str, Any]] = []
        for srv in target_servers:
            for tool in self.get_server_tools(srv, include_restricted=False):
                if tool_names is not None and tool.name not in tool_names:
                    continue
                schema = tool.input_schema or {"type": "object", "properties": {}, "required": []}
                specs.append(
                    {
                        "type": "function",
                        "function": {
                            "name": tool.name,
                            "description": f"[{tool.server}] {tool.description}",
                            "parameters": schema,
                        },
                    }
                )
        return specs

    def validate_and_normalize_args(
        self,
        server: ServerName,
        tool_name: str,
        raw_args: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Validate arguments against the discovered MCP JSON Schema, applying documented safe defaults."""
        tool = self._registries[server].get(tool_name)
        if not tool:
            raise ToolValidationError(f"Tool '{tool_name}' is not registered on server '{server}'.")
        if not tool.read_only:
            raise ToolValidationError(
                f"Tool '{tool_name}' on '{server}' is not read-only and requires explicit approval."
            )

        args = dict(raw_args or {})
        schema = tool.input_schema or {"type": "object", "properties": {}}
        properties = schema.get("properties", {})
        required = set(schema.get("required", []))

        # Strip unknown keys if additionalProperties is False
        if schema.get("additionalProperties") is False:
            unknown = [k for k in args.keys() if k not in properties]
            if unknown:
                raise ToolValidationError(
                    f"Unexpected parameter(s) {unknown} for tool '{tool_name}' on '{server}'."
                )

        # Normalize stock symbols to uppercase when present
        if "symbol" in args and isinstance(args["symbol"], str):
            args["symbol"] = args["symbol"].strip().upper()
        if "symbols" in args and isinstance(args["symbols"], list):
            args["symbols"] = [s.strip().upper() if isinstance(s, str) else s for s in args["symbols"]]

        # Fill documented safe defaults for fields marked required by NSE MCP servers
        # when the schema description specifies default/omit semantics (e.g., pass 0 / '' / 'today').
        args = _apply_documented_defaults(tool_name, args, properties, required)

        # Coerce integer fields if LLM passed numeric strings
        for key, prop in properties.items():
            if key in args and prop.get("type") == "integer" and isinstance(args[key], str):
                try:
                    args[key] = int(args[key])
                except ValueError:
                    pass

        try:
            jsonschema.validate(instance=args, schema=schema)
        except jsonschema.ValidationError as exc:
            raise ToolValidationError(f"Invalid arguments for '{tool_name}': {exc.message}") from exc

        return args


def _apply_documented_defaults(
    tool_name: str,
    args: Dict[str, Any],
    properties: Dict[str, Any],
    required: set[str],
) -> Dict[str, Any]:
    """Fill safe defaults for optional-in-practice parameters that NSE MCP schemas put in `required`."""
    today_str = date.today().isoformat()
    five_years_ago_str = (date.today() - timedelta(days=365 * 5)).isoformat()

    defaults_by_field: Dict[str, Any] = {
        "limit": 0,
        "symbolFilter": "",
        "group": "",
        "nameFilter": "",
        "indexName": "" if tool_name == "nse_get_market_movers" else "Nifty 50",
        "endDate": "today",
        "date": "today",
        "filter": "",
        "months": 0,
        "days": 30,
        "n": 10,
        "scope": "equity",
        "period": "1D",
        "sortBy": "volume",
        "fromDate": five_years_ago_str,
        "toDate": today_str,
    }

    # `get_ltp_by_date` truly needs a specific date; do not silently default it to today
    if tool_name == "get_ltp_by_date":
        defaults_by_field.pop("date", None)

    # `cm_get_index_quote` and `get_index_history` require an explicit index name
    if tool_name in {"cm_get_index_quote", "get_index_history", "get_index_performance", "get_index_valuation"}:
        defaults_by_field.pop("indexName", None)

    for req_field in required:
        if req_field not in args or args[req_field] is None:
            if req_field in defaults_by_field and req_field in properties:
                args[req_field] = defaults_by_field[req_field]
    return args


def classify_tool_read_only(tool_name: str) -> bool:
    return tool_name not in RESTRICTED_ADMIN_TOOLS
