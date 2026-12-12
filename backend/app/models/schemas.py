from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


ServerName = Literal["cm-market", "nse-bhavcopy"]


class MCPToolInfo(BaseModel):
    server: ServerName
    name: str
    description: str
    input_schema: Dict[str, Any] = Field(default_factory=dict)
    read_only: bool = True


class MCPServerStatus(BaseModel):
    server: ServerName
    url: str
    connected: bool
    server_info: Optional[Dict[str, Any]] = None
    instructions: Optional[str] = None
    tool_count: int = 0
    tools: List[MCPToolInfo] = Field(default_factory=list)
    last_checked: Optional[datetime] = None
    last_error: Optional[str] = None
    freshness: Optional[Dict[str, Any]] = None


class ToolExecutionRecord(BaseModel):
    id: str
    server: ServerName
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    status: Literal["running", "success", "error", "blocked"] = "success"
    summary: str = ""
    raw_preview: Optional[Any] = None
    error: Optional[str] = None
    duration_ms: Optional[float] = None
    timestamp: str = ""


class ChartPayload(BaseModel):
    id: str
    chart_type: Literal[
        "price_history",
        "volume",
        "comparison",
        "market_breadth",
        "fifty_two_week",
        "movers_table",
    ]
    title: str
    subtitle: Optional[str] = None
    unit: Optional[str] = None
    date_range: Optional[str] = None
    data_timestamp: Optional[str] = None
    source_server: Optional[str] = None
    series_keys: List[str] = Field(default_factory=list)
    data: List[Dict[str, Any]] = Field(default_factory=list)
    meta: Dict[str, Any] = Field(default_factory=dict)


class LLMProviderPublicView(BaseModel):
    id: str
    name: str
    provider_type: str
    base_url: str
    model: str
    temperature: float
    max_tokens: int
    supports_native_tools: bool
    is_active: bool
    has_api_key: bool
    api_key_masked: str = ""
    suggested_models: List[str] = Field(default_factory=list)


class LLMProviderUpsert(BaseModel):
    id: Optional[str] = None
    name: str = Field(min_length=1, max_length=80)
    provider_type: str = Field(default="custom", max_length=40)
    base_url: str = Field(min_length=8, max_length=300)
    api_key: Optional[str] = Field(default=None, max_length=500)
    model: str = Field(min_length=1, max_length=120)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=4096, ge=128, le=32768)
    supports_native_tools: bool = True
    activate: bool = True

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, v: str) -> str:
        stripped = v.strip().rstrip("/")
        if not (stripped.startswith("http://") or stripped.startswith("https://")):
            raise ValueError("API base URL must start with http:// or https://")
        return stripped


class LLMModelSwitchRequest(BaseModel):
    provider_id: str
    model: Optional[str] = Field(default=None, max_length=120)


class LLMModelsProbeRequest(BaseModel):
    provider_id: str
    base_url: str = Field(min_length=8, max_length=300)
    api_key: Optional[str] = Field(default=None, max_length=500)


class MessageRecord(BaseModel):
    id: str
    conversation_id: str
    role: Literal["user", "assistant", "system"]
    content: str
    tool_calls: List[ToolExecutionRecord] = Field(default_factory=list)
    charts: List[ChartPayload] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: str


class ConversationSummary(BaseModel):
    id: str
    title: str
    summary: Optional[str] = None
    provider_id: Optional[str] = None
    model: Optional[str] = None
    created_at: str
    updated_at: str
    message_count: int = 0


class ConversationDetail(ConversationSummary):
    messages: List[MessageRecord] = Field(default_factory=list)


class ConversationCreate(BaseModel):
    title: str = Field(default="New Research Chat", max_length=160)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=160)


class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str = Field(min_length=1, max_length=12000)
    provider_id: Optional[str] = None
    model: Optional[str] = None


class RegenerateRequest(BaseModel):
    conversation_id: str
    provider_id: Optional[str] = None
    model: Optional[str] = None
