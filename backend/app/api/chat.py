from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.models.schemas import (
    ChatRequest,
    ConversationCreate,
    ConversationUpdate,
    RegenerateRequest,
)

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _sse_format(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@router.get("/conversations")
async def list_conversations(request: Request, search: Optional[str] = Query(default=None, max_length=120)):
    db = request.app.state.db
    items = await db.list_conversations(search=search)
    return {"conversations": items}


@router.post("/conversations")
async def create_conversation(payload: ConversationCreate, request: Request):
    db = request.app.state.db
    active = await db.get_active_provider()
    conv = await db.create_conversation(
        title=payload.title,
        provider_id=active["id"] if active else None,
        model=active["model"] if active else None,
    )
    return {"conversation": conv}


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, request: Request):
    db = request.app.state.db
    conv = await db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"conversation": conv}


@router.patch("/conversations/{conversation_id}")
async def rename_conversation(conversation_id: str, payload: ConversationUpdate, request: Request):
    db = request.app.state.db
    updated = await db.rename_conversation(conversation_id, payload.title.strip())
    if not updated:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"conversation": updated}


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, request: Request):
    db = request.app.state.db
    deleted = await db.delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True, "id": conversation_id}


@router.post("/stream")
async def chat_stream(payload: ChatRequest, request: Request):
    """Stream agent routing, tool execution trace, charts, and tokens via SSE."""
    settings = request.app.state.settings
    if len(payload.message) > settings.max_request_chars:
        raise HTTPException(
            status_code=413,
            detail=f"Message exceeds max length of {settings.max_request_chars} characters.",
        )

    agent_service = request.app.state.agent_service

    async def event_generator():
        async for evt in agent_service.run_chat_stream(
            message=payload.message,
            conversation_id=payload.conversation_id,
            provider_id=payload.provider_id,
            model_override=payload.model,
            save_user_message=True,
        ):
            if await request.is_disconnected():
                break
            yield _sse_format(evt["event"], evt["data"])

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/regenerate")
async def regenerate_response(payload: RegenerateRequest, request: Request):
    """Delete the trailing assistant turn and re-run the last user query."""
    db = request.app.state.db
    last_user_msg = await db.delete_last_assistant_message(payload.conversation_id)
    if not last_user_msg:
        raise HTTPException(status_code=404, detail="No user message found to regenerate.")

    agent_service = request.app.state.agent_service

    async def event_generator():
        async for evt in agent_service.run_chat_stream(
            message=last_user_msg,
            conversation_id=payload.conversation_id,
            provider_id=payload.provider_id,
            model_override=payload.model,
            save_user_message=False,
        ):
            if await request.is_disconnected():
                break
            yield _sse_format(evt["event"], evt["data"])

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
