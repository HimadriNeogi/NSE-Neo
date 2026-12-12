from __future__ import annotations

import asyncio
import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request

from app.config import PROVIDER_PRESETS
from app.models.database import mask_secret
from app.models.schemas import (
    LLMModelSwitchRequest,
    LLMModelsProbeRequest,
    LLMProviderPublicView,
    LLMProviderUpsert,
)
from app.services.llm_service import LLMRuntimeConfig, LLMServiceError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _to_public_view(
    row: dict,
    request: Request,
    live_models: Optional[List[str]] = None,
) -> LLMProviderPublicView:
    settings = request.app.state.settings
    pid = row["id"]
    stored_key = (row.get("api_key") or "").strip()
    env_key = settings.get_env_key_for_provider(pid)
    effective_key = stored_key or env_key
    has_key = bool(effective_key)
    current_model = row["model"]

    is_active = bool(row.get("is_active", 0))

    # Only surface live models for the active provider so the selector stays scoped dynamically
    models: List[str] = []
    if is_active:
        if live_models:
            models = list(dict.fromkeys([current_model, *live_models]))
        else:
            models = [current_model]

    masked = mask_secret(stored_key) if stored_key else ("Configured via .env" if env_key else "")
    return LLMProviderPublicView(
        id=pid,
        name=row["name"],
        provider_type=row["provider_type"],
        base_url=row["base_url"],
        model=current_model,
        temperature=float(row.get("temperature", 0.2)),
        max_tokens=int(row.get("max_tokens", 4096)),
        supports_native_tools=bool(row.get("supports_native_tools", 1)),
        is_active=is_active,
        has_api_key=has_key,
        api_key_masked=masked,
        suggested_models=models,
    )


async def _fetch_live_models_for_rows(rows: List[dict], request: Request) -> Dict[str, List[str]]:
    agent_service = request.app.state.agent_service
    llm_service = request.app.state.llm_service
    settings = request.app.state.settings

    results: Dict[str, List[str]] = {}

    async def _probe(row: dict) -> None:
        if not bool(row.get("is_active", 0)):
            return
        pid = row["id"]
        stored_key = (row.get("api_key") or "").strip()
        env_key = settings.get_env_key_for_provider(pid)
        is_local = str(row.get("base_url", "")).startswith(("http://127.0.0.1", "http://localhost"))
        if not (stored_key or env_key or is_local):
            return
        try:
            cfg = await agent_service.resolve_llm_config(provider_id=pid)
            results[pid] = await llm_service.list_models(cfg)
        except Exception as exc:
            logger.debug("Could not fetch live /models for '%s': %s", pid, exc)
            results[pid] = []

    await asyncio.gather(*(_probe(r) for r in rows))
    return results


@router.get("/providers")
async def list_providers(request: Request):
    """List configured LLM providers with live-discovered models and masked API keys."""
    db = request.app.state.db
    rows = await db.list_providers()
    live_map = await _fetch_live_models_for_rows(rows, request)
    return {
        "providers": [_to_public_view(r, request, live_map.get(r["id"])).model_dump() for r in rows],
        "presets": PROVIDER_PRESETS,
    }


@router.get("/providers/{provider_id}/models")
async def list_provider_models(provider_id: str, request: Request):
    """Fetch live available models from the selected provider's /models endpoint."""
    agent_service = request.app.state.agent_service
    llm_service = request.app.state.llm_service
    try:
        cfg = await agent_service.resolve_llm_config(provider_id=provider_id)
        models = await llm_service.list_models(cfg)
        return {"provider_id": provider_id, "models": models}
    except LLMServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch models: {exc}") from exc


@router.post("/providers/models")
async def probe_provider_models(payload: LLMModelsProbeRequest, request: Request):
    """Fetch live models using form base_url + optional api_key (falling back to stored/env key)."""
    db = request.app.state.db
    settings = request.app.state.settings
    llm_service = request.app.state.llm_service

    row = await db.get_provider(payload.provider_id)
    stored_key = (row.get("api_key") or "").strip() if row else ""
    env_key = settings.get_env_key_for_provider(payload.provider_id)
    effective_key = (payload.api_key or "").strip() or stored_key or env_key

    cfg = LLMRuntimeConfig(
        provider_id=payload.provider_id,
        provider_name=row["name"] if row else payload.provider_id,
        provider_type=row["provider_type"] if row else "custom",
        base_url=payload.base_url.strip().rstrip("/"),
        api_key=effective_key,
        model=row["model"] if row else "auto",
    )
    try:
        models = await llm_service.list_models(cfg)
        return {"provider_id": payload.provider_id, "models": models}
    except LLMServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch models: {exc}") from exc


@router.post("/providers")
async def upsert_provider(payload: LLMProviderUpsert, request: Request):
    """Create or update an LLM provider configuration without restarting the backend."""
    db = request.app.state.db
    saved = await db.upsert_provider(payload.model_dump())
    live_map = await _fetch_live_models_for_rows([saved], request)
    return {"provider": _to_public_view(saved, request, live_map.get(saved["id"])).model_dump()}


@router.post("/providers/switch")
async def switch_active_provider(payload: LLMModelSwitchRequest, request: Request):
    """Dynamically switch active LLM provider and/or model."""
    db = request.app.state.db
    updated = await db.set_active_provider(payload.provider_id, payload.model)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Provider '{payload.provider_id}' not found.")
    live_map = await _fetch_live_models_for_rows([updated], request)
    return {"provider": _to_public_view(updated, request, live_map.get(updated["id"])).model_dump()}


@router.post("/providers/{provider_id}/test")
async def test_provider(provider_id: str, request: Request):
    """Test connectivity and model responsiveness for a configured LLM provider."""
    agent_service = request.app.state.agent_service
    llm_service = request.app.state.llm_service
    try:
        cfg = await agent_service.resolve_llm_config(provider_id=provider_id)
        result = await llm_service.test_connection(cfg)
        return result
    except LLMServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
