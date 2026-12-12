from pathlib import Path
from typing import Dict

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables or local .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server binding
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)
    log_level: str = Field(default="INFO")

    # SQLite storage
    database_path: str = Field(default=str(BASE_DIR / "data" / "nse_intelligence.db"))

    # Official NSE MCP endpoints (read-only)
    nse_cm_market_url: str = Field(default="https://mcp.nseindia.in/cmmkt/mcp")
    nse_bhavcopy_url: str = Field(default="https://mcp.nseindia.in/bhavcopy/cm/mcp")

    # MCP reliability settings
    mcp_connect_timeout_seconds: float = Field(default=15.0)
    mcp_call_timeout_seconds: float = Field(default=30.0)
    mcp_max_retries: int = Field(default=2)
    mcp_retry_base_delay_seconds: float = Field(default=0.75)

    # Default LLM settings (OpenAI-compatible)
    default_llm_provider: str = Field(default="openrouter")
    default_llm_base_url: str = Field(default="https://openrouter.ai/api/v1")
    default_llm_api_key: str = Field(default="")
    default_llm_model: str = Field(default="openai/gpt-4o-mini")
    default_llm_temperature: float = Field(default=0.2)
    default_llm_max_tokens: int = Field(default=4096)

    # Optional provider-specific environment API keys (never sent to frontend)
    openrouter_api_key: str = Field(default="")
    openllmapi_api_key: str = Field(default="")
    freellmapi_api_key: str = Field(default="")
    openai_api_key: str = Field(default="")

    # Agent & request guardrails
    max_tool_calls_per_turn: int = Field(default=8, ge=1, le=20)
    max_request_chars: int = Field(default=12000, ge=256, le=100000)
    max_context_messages: int = Field(default=24, ge=4, le=100)
    max_context_chars: int = Field(default=32000, ge=4000, le=200000)

    def get_env_key_for_provider(self, provider_id: str) -> str:
        """Return environment API key for a known provider id if configured."""
        mapping: Dict[str, str] = {
            "openrouter": self.openrouter_api_key,
            "openllmapi": self.openllmapi_api_key,
            "freellmapi": self.freellmapi_api_key,
            "openai": self.openai_api_key,
        }
        return mapping.get(provider_id.lower(), "") or self.default_llm_api_key


PROVIDER_PRESETS = [
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "provider_type": "openrouter",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "openai/gpt-4o-mini",
        "supports_native_tools": True,
        "suggested_models": [
            "openai/gpt-4o-mini",
            "openai/gpt-4.1-mini",
            "anthropic/claude-3.5-sonnet",
            "google/gemini-2.5-flash",
            "meta-llama/llama-3.3-70b-instruct",
        ],
    },
    {
        "id": "openllmapi",
        "name": "OpenLLMAPI",
        "provider_type": "openllmapi",
        "base_url": "https://api.openllmapi.com/v1",
        "model": "gpt-4o-mini",
        "supports_native_tools": True,
        "suggested_models": [
            "gpt-4o-mini",
            "gpt-4o",
            "deepseek-chat",
            "llama-3.3-70b-instruct",
        ],
    },
    {
        "id": "freellmapi",
        "name": "FreeLLMAPI",
        "provider_type": "freellmapi",
        "base_url": "https://api.freellmapi.com/v1",
        "model": "gpt-4o-mini",
        "supports_native_tools": False,
        "suggested_models": [
            "auto",
            "gpt-4o-mini",
            "llama-3.1-8b-instruct",
            "mistral-7b-instruct",
        ],
    },
    {
        "id": "custom",
        "name": "Custom OpenAI-Compatible",
        "provider_type": "custom",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:14b",
        "supports_native_tools": True,
        "suggested_models": [
            "qwen2.5:14b",
            "llama3.1:8b",
            "mistral:7b",
        ],
    },
]

_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
