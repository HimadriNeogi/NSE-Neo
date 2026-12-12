from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.config import Settings
from app.models.database import Database


class ConversationService:
    """Manages persistent conversations and bounded context-window history."""

    def __init__(self, db: Database, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    async def get_or_create_conversation(
        self,
        conversation_id: Optional[str],
        first_message: str,
        provider_id: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        if conversation_id:
            conv = await self.db.get_conversation(conversation_id)
            if conv:
                return conv
        title = _derive_title(first_message)
        created = await self.db.create_conversation(title=title, provider_id=provider_id, model=model)
        created["messages"] = []
        return created

    def build_context_messages(self, conversation: Dict[str, Any]) -> List[Dict[str, str]]:
        """
        Return a bounded slice of conversation history plus a rolling summary of older turns
        so context never grows indefinitely across long sessions.
        """
        all_msgs: List[Dict[str, Any]] = conversation.get("messages", [])
        summary: str = (conversation.get("summary") or "").strip()

        max_msgs = self.settings.max_context_messages
        max_chars = self.settings.max_context_chars

        # Keep most recent messages within message and character limits
        recent: List[Dict[str, str]] = []
        char_budget = max_chars
        for msg in reversed(all_msgs[-max_msgs:]):
            role = msg.get("role", "user")
            if role not in ("user", "assistant"):
                continue
            content = str(msg.get("content") or "")
            if len(content) > 4000:
                content = content[:4000] + "\n...[truncated older content]"
            if char_budget - len(content) < 0 and recent:
                break
            char_budget -= len(content)
            recent.append({"role": role, "content": content})

        recent.reverse()

        # Compact overflow messages into rolling summary text if needed
        overflow_count = max(0, len(all_msgs) - len(recent))
        if overflow_count > 0:
            older_msgs = all_msgs[:overflow_count]
            older_digest = _compact_messages_digest(older_msgs)
            combined_summary = f"{summary}\n{older_digest}".strip() if summary else older_digest
            if len(combined_summary) > 2000:
                combined_summary = combined_summary[-2000:]
            recent.insert(
                0,
                {
                    "role": "system",
                    "content": f"Summary of earlier conversation turns:\n{combined_summary}",
                },
            )
        elif summary:
            recent.insert(
                0,
                {
                    "role": "system",
                    "content": f"Summary of earlier conversation turns:\n{summary}",
                },
            )

        return recent

    async def refresh_summary_if_needed(self, conversation_id: str) -> None:
        conv = await self.db.get_conversation(conversation_id)
        if not conv:
            return
        msgs = conv.get("messages", [])
        if len(msgs) > self.settings.max_context_messages:
            older = msgs[: len(msgs) - self.settings.max_context_messages]
            digest = _compact_messages_digest(older)
            await self.db.update_conversation_summary(conversation_id, digest[:2000])


def _derive_title(first_message: str) -> str:
    clean = " ".join(first_message.strip().split())
    if not clean:
        return "New Research Chat"
    if len(clean) <= 52:
        return clean
    return clean[:49].rstrip() + "..."


def _compact_messages_digest(messages: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for m in messages[-12:]:
        role = m.get("role", "user").upper()
        snippet = " ".join(str(m.get("content") or "").split())[:160]
        if snippet:
            lines.append(f"- {role}: {snippet}")
    return "\n".join(lines)
