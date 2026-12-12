from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)


class LLMServiceError(RuntimeError):
    """Raised when an OpenAI-compatible LLM provider request fails."""


@dataclass
class LLMRuntimeConfig:
    provider_id: str
    provider_name: str
    provider_type: str
    base_url: str
    api_key: str
    model: str
    temperature: float = 0.2
    max_tokens: int = 4096
    supports_native_tools: bool = True


@dataclass
class LLMToolCall:
    id: str
    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMCompletionResult:
    content: str
    tool_calls: List[LLMToolCall] = field(default_factory=list)
    used_fallback_protocol: bool = False
    finish_reason: Optional[str] = None


class LLMService:
    """OpenAI-compatible LLM adapter supporting native tool calling and controlled JSON fallback."""

    def __init__(self, timeout_seconds: float = 90.0, max_retries: int = 2) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def _build_headers(self, cfg: LLMRuntimeConfig) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if cfg.api_key:
            headers["Authorization"] = f"Bearer {cfg.api_key}"
        if cfg.provider_type == "openrouter" or "openrouter.ai" in cfg.base_url:
            headers["HTTP-Referer"] = "http://127.0.0.1:5173"
            headers["X-Title"] = "NSE Intelligence"
        return headers

    def _validate_config(self, cfg: LLMRuntimeConfig) -> None:
        if not cfg.base_url:
            raise LLMServiceError("LLM API base URL is not configured.")
        if not cfg.model:
            raise LLMServiceError("LLM model identifier is not configured.")
        is_local = cfg.base_url.startswith("http://127.0.0.1") or cfg.base_url.startswith("http://localhost")
        if not cfg.api_key and not is_local:
            raise LLMServiceError(
                f"No API key configured for provider '{cfg.provider_name}'. "
                "Add an API key in Settings or set it in backend/.env."
            )

    async def complete_with_tools(
        self,
        cfg: LLMRuntimeConfig,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> LLMCompletionResult:
        """Execute a non-streaming completion supporting native tools or controlled fallback."""
        self._validate_config(cfg)

        if tools and cfg.supports_native_tools:
            try:
                return await self._native_tool_completion(cfg, messages, tools)
            except LLMServiceError as exc:
                msg = str(exc).lower()
                # Detect providers/models that reject OpenAI `tools` parameter
                if any(
                    hint in msg
                    for hint in (
                        "tool",
                        "function calling",
                        "unsupported",
                        "not supported",
                        "invalid_request_error",
                        "400",
                        "422",
                    )
                ):
                    logger.info(
                        "Provider '%s' model '%s' rejected native tools (%s); switching to controlled fallback.",
                        cfg.provider_name,
                        cfg.model,
                        exc,
                    )
                else:
                    raise

        if tools:
            return await self._fallback_tool_completion(cfg, messages, tools)

        return await self._native_tool_completion(cfg, messages, None)

    async def _native_tool_completion(
        self,
        cfg: LLMRuntimeConfig,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]],
    ) -> LLMCompletionResult:
        payload: Dict[str, Any] = {
            "model": cfg.model,
            "messages": messages,
            "temperature": cfg.temperature,
            "max_tokens": cfg.max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        data = await self._post_json(cfg, f"{cfg.base_url.rstrip('/')}/chat/completions", payload)
        return _parse_openai_response(data)

    async def _fallback_tool_completion(
        self,
        cfg: LLMRuntimeConfig,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
    ) -> LLMCompletionResult:
        """
        Controlled fallback for models without native tool-calling support.
        Tool schemas are described in the prompt and parsed strictly into validated JSON tool calls.
        """
        catalog_lines = []
        for t in tools:
            fn = t.get("function", {})
            desc_one_line = " ".join(str(fn.get("description", "")).split())[:150]
            catalog_lines.append(
                f"- {fn.get('name')}: {desc_one_line} | schema={json.dumps(fn.get('parameters', {}))}"
            )

        has_tool_results = any(
            m.get("role") == "tool" or "[TOOL RESULT:" in str(m.get("content", ""))
            for m in messages
        )

        fallback_instruction = (
            "TOOL CALLING PROTOCOL (JSON ONLY WHEN CALLING TOOLS):\n"
            "You have NO real-time or historical NSE prices in memory. NEVER invent or recall market numbers.\n"
            "To fetch data from NSE MCP tools, respond with ONLY JSON object(s) (one per line, or a JSON array):\n"
            '{"action":"call_tool","tool":"<exact_tool_name>","arguments":{...}}\n'
            "Do NOT include any prose, tables, or markdown when calling tools.\n"
            "Only write a normal Markdown answer AFTER you receive [TOOL RESULT: ...] messages (or if you need to ask the user a clarifying question with zero prices).\n"
            "Available tools:\n" + "\n".join(catalog_lines)
        )

        augmented = [{"role": "system", "content": fallback_instruction}, *messages]
        if not has_tool_results:
            augmented.append(
                {
                    "role": "system",
                    "content": "No NSE MCP tool has been called yet for this turn. Output ONLY JSON tool call(s) now if the user is asking for NSE data.",
                }
            )
        payload: Dict[str, Any] = {
            "model": cfg.model,
            "messages": augmented,
            "temperature": min(cfg.temperature, 0.2),
            "max_tokens": cfg.max_tokens,
        }
        data = await self._post_json(cfg, f"{cfg.base_url.rstrip('/')}/chat/completions", payload)
        parsed = _parse_openai_response(data)

        # Check if model emitted one or more controlled JSON tool requests
        tool_calls = _extract_fallback_tool_calls(parsed.content)
        if tool_calls:
            return LLMCompletionResult(
                content="",
                tool_calls=tool_calls,
                used_fallback_protocol=True,
                finish_reason=parsed.finish_reason,
            )
        return LLMCompletionResult(
            content=parsed.content,
            tool_calls=[],
            used_fallback_protocol=True,
            finish_reason=parsed.finish_reason,
        )

    async def stream_completion(
        self,
        cfg: LLMRuntimeConfig,
        messages: List[Dict[str, Any]],
    ) -> AsyncGenerator[str, None]:
        """Stream final assistant response tokens from an OpenAI-compatible API."""
        self._validate_config(cfg)
        url = f"{cfg.base_url.rstrip('/')}/chat/completions"
        payload: Dict[str, Any] = {
            "model": cfg.model,
            "messages": messages,
            "temperature": cfg.temperature,
            "max_tokens": cfg.max_tokens,
            "stream": True,
        }

        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            async with client.stream(
                "POST",
                url,
                headers=self._build_headers(cfg),
                json=payload,
            ) as response:
                if response.status_code >= 400:
                    body = (await response.aread()).decode("utf-8", errors="replace")
                    raise LLMServiceError(f"LLM API error {response.status_code}: {body[:400]}")

                content_type = response.headers.get("content-type", "")
                if "application/json" in content_type and "text/event-stream" not in content_type:
                    raw = (await response.aread()).decode("utf-8", errors="replace")
                    data = json.loads(raw)
                    parsed = _parse_openai_response(data)
                    if parsed.content:
                        yield parsed.content
                    return

                async for line in response.aiter_lines():
                    if not line:
                        continue
                    if line.startswith("data: "):
                        chunk_str = line[6:].strip()
                    elif line.startswith("data:"):
                        chunk_str = line[5:].strip()
                    else:
                        continue
                    if chunk_str == "[DONE]":
                        break
                    try:
                        chunk_obj = json.loads(chunk_str)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk_obj.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    token = delta.get("content")
                    if token:
                        yield token

    async def test_connection(self, cfg: LLMRuntimeConfig) -> Dict[str, Any]:
        """Verify provider credentials & model responsiveness with a tiny request."""
        self._validate_config(cfg)
        res = await self._native_tool_completion(
            cfg,
            [{"role": "user", "content": "Reply with OK."}],
            tools=None,
        )
        return {"ok": True, "model": cfg.model, "reply_preview": res.content[:80]}

    async def list_models(self, cfg: LLMRuntimeConfig, timeout_seconds: float = 6.0) -> List[str]:
        """Fetch live available model IDs from an OpenAI-compatible GET /models endpoint."""
        self._validate_config(cfg)
        url = f"{cfg.base_url.rstrip('/')}/models"
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            resp = await client.get(url, headers=self._build_headers(cfg))
            if resp.status_code >= 400:
                raise LLMServiceError(
                    f"Provider '{cfg.provider_name}' /models returned HTTP {resp.status_code}: {resp.text[:300]}"
                )
            payload = resp.json()

        raw_items: List[Any] = []
        if isinstance(payload, dict):
            if isinstance(payload.get("data"), list):
                raw_items = payload["data"]
            elif isinstance(payload.get("models"), list):
                raw_items = payload["models"]
        elif isinstance(payload, list):
            raw_items = payload

        models: List[str] = []
        seen: set[str] = set()
        for item in raw_items:
            model_id: Optional[str] = None
            if isinstance(item, str):
                model_id = item.strip()
            elif isinstance(item, dict):
                raw_id = item.get("id") or item.get("name") or item.get("model")
                if isinstance(raw_id, str):
                    model_id = raw_id.strip()
            if model_id and model_id not in seen:
                seen.add(model_id)
                models.append(model_id)
        return models

    async def _post_json(
        self,
        cfg: LLMRuntimeConfig,
        url: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        last_error: Optional[str] = None
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            for attempt in range(self.max_retries + 1):
                try:
                    resp = await client.post(url, headers=self._build_headers(cfg), json=payload)
                    if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                        await asyncio.sleep(0.8 * (2**attempt))
                        continue
                    if resp.status_code >= 400:
                        raise LLMServiceError(
                            f"LLM provider '{cfg.provider_name}' returned HTTP {resp.status_code}: {resp.text[:500]}"
                        )
                    return resp.json()
                except httpx.TimeoutException as exc:
                    last_error = f"LLM request timed out: {exc}"
                    if attempt < self.max_retries:
                        await asyncio.sleep(0.8 * (2**attempt))
                        continue
                except httpx.RequestError as exc:
                    last_error = f"LLM network error: {exc}"
                    if attempt < self.max_retries:
                        await asyncio.sleep(0.8 * (2**attempt))
                        continue
        raise LLMServiceError(last_error or "Unknown LLM API failure.")


def _parse_openai_response(data: Dict[str, Any]) -> LLMCompletionResult:
    choices = data.get("choices") or []
    if not choices:
        if "error" in data:
            raise LLMServiceError(f"LLM API error: {data['error']}")
        raise LLMServiceError("LLM provider returned no completion choices.")

    choice = choices[0]
    message = choice.get("message") or {}
    content = message.get("content") or ""
    raw_tool_calls = message.get("tool_calls") or []
    parsed_calls: List[LLMToolCall] = []

    for idx, tc in enumerate(raw_tool_calls):
        fn = tc.get("function") or {}
        name = fn.get("name", "")
        raw_args = fn.get("arguments", "{}")
        if isinstance(raw_args, str):
            try:
                args = json.loads(raw_args) if raw_args.strip() else {}
            except json.JSONDecodeError:
                args = {}
        elif isinstance(raw_args, dict):
            args = raw_args
        else:
            args = {}
        if name:
            parsed_calls.append(
                LLMToolCall(
                    id=str(tc.get("id") or f"call_{idx}"),
                    name=name,
                    arguments=args,
                )
            )

    return LLMCompletionResult(
        content=content,
        tool_calls=parsed_calls,
        finish_reason=choice.get("finish_reason"),
    )


def _extract_fallback_tool_calls(text: str) -> List[LLMToolCall]:
    """Extract one or more controlled JSON tool-call objects from fallback model output."""
    if not text:
        return []

    # Strip markdown code fences if present while preserving multi-line JSON objects
    cleaned = re.sub(r"```(?:json)?", "", text, flags=re.IGNORECASE).replace("```", "").strip()
    decoder = json.JSONDecoder()
    calls: List[LLMToolCall] = []
    idx = 0
    length = len(cleaned)

    while idx < length:
        # Advance to next potential JSON object or array
        next_brace = cleaned.find("{", idx)
        next_bracket = cleaned.find("[", idx)
        candidates = [pos for pos in (next_brace, next_bracket) if pos != -1]
        if not candidates:
            break
        start = min(candidates)
        try:
            obj, end = decoder.raw_decode(cleaned, start)
        except json.JSONDecodeError:
            idx = start + 1
            continue

        idx = end
        items = obj if isinstance(obj, list) else [obj]
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("action") != "call_tool":
                continue
            tool_name = item.get("tool") or item.get("tool_name") or item.get("name")
            args = item.get("arguments")
            if args is None:
                args = item.get("args", {})
            if isinstance(tool_name, str) and tool_name.strip() and isinstance(args, dict):
                calls.append(
                    LLMToolCall(
                        id=f"fallback_call_{len(calls) + 1}",
                        name=tool_name.strip(),
                        arguments=args,
                    )
                )

    return calls
