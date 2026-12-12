from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiosqlite

from app.config import PROVIDER_PRESETS, Settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def mask_secret(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "*" * len(secret)
    return f"{secret[:4]}...{secret[-4:]}"


class Database:
    """Async SQLite persistence layer for conversations, messages, and LLM provider configs."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    async def initialize(self, settings: Settings) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA journal_mode=WAL;")
            await db.execute("PRAGMA foreign_keys=ON;")

            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    summary TEXT DEFAULT '',
                    provider_id TEXT,
                    model TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tool_calls_json TEXT DEFAULT '[]',
                    charts_json TEXT DEFAULT '[]',
                    metadata_json TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );
                """
            )
            await db.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_messages_conversation_created
                ON messages(conversation_id, created_at);
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS llm_providers (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    provider_type TEXT NOT NULL,
                    base_url TEXT NOT NULL,
                    api_key TEXT DEFAULT '',
                    model TEXT NOT NULL,
                    temperature REAL NOT NULL DEFAULT 0.2,
                    max_tokens INTEGER NOT NULL DEFAULT 4096,
                    supports_native_tools INTEGER NOT NULL DEFAULT 1,
                    is_active INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS user_preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            await db.commit()
            await self._seed_default_providers(db, settings)

    async def _seed_default_providers(self, db: aiosqlite.Connection, settings: Settings) -> None:
        async with db.execute("SELECT COUNT(*) FROM llm_providers;") as cursor:
            row = await cursor.fetchone()
            count = row[0] if row else 0
        if count > 0:
            return

        now = utc_now_iso()
        for preset in PROVIDER_PRESETS:
            pid = preset["id"]
            is_default = pid == settings.default_llm_provider.lower()
            base_url = settings.default_llm_base_url if is_default and settings.default_llm_base_url else preset["base_url"]
            model = settings.default_llm_model if is_default and settings.default_llm_model else preset["model"]
            temp = settings.default_llm_temperature if is_default else 0.2
            max_tok = settings.default_llm_max_tokens if is_default else 4096

            await db.execute(
                """
                INSERT INTO llm_providers (
                    id, name, provider_type, base_url, api_key, model,
                    temperature, max_tokens, supports_native_tools, is_active, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    preset["name"],
                    preset["provider_type"],
                    base_url,
                    "",  # env keys are resolved dynamically at runtime without writing secrets to DB
                    model,
                    temp,
                    max_tok,
                    1 if preset["supports_native_tools"] else 0,
                    1 if is_default else 0,
                    now,
                ),
            )
        await db.commit()

    # --- Conversation & Message CRUD ---

    async def create_conversation(
        self,
        title: str = "New Research Chat",
        provider_id: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        conv_id = str(uuid.uuid4())
        now = utc_now_iso()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA foreign_keys=ON;")
            await db.execute(
                """
                INSERT INTO conversations (id, title, summary, provider_id, model, created_at, updated_at)
                VALUES (?, ?, '', ?, ?, ?, ?)
                """,
                (conv_id, title, provider_id, model, now, now),
            )
            await db.commit()
        return {
            "id": conv_id,
            "title": title,
            "summary": "",
            "provider_id": provider_id,
            "model": model,
            "created_at": now,
            "updated_at": now,
            "message_count": 0,
        }

    async def list_conversations(self, search: Optional[str] = None) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            if search and search.strip():
                pattern = f"%{search.strip()}%"
                query = """
                    SELECT c.*, COUNT(m.id) AS message_count
                    FROM conversations c
                    LEFT JOIN messages m ON m.conversation_id = c.id
                    WHERE c.title LIKE ? OR EXISTS (
                        SELECT 1 FROM messages m2 WHERE m2.conversation_id = c.id AND m2.content LIKE ?
                    )
                    GROUP BY c.id
                    ORDER BY c.updated_at DESC
                """
                params = (pattern, pattern)
            else:
                query = """
                    SELECT c.*, COUNT(m.id) AS message_count
                    FROM conversations c
                    LEFT JOIN messages m ON m.conversation_id = c.id
                    GROUP BY c.id
                    ORDER BY c.updated_at DESC
                """
                params = ()
            async with db.execute(query, params) as cursor:
                rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def get_conversation(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
            ) as cursor:
                conv_row = await cursor.fetchone()
            if not conv_row:
                return None

            async with db.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (conversation_id,),
            ) as cursor:
                msg_rows = await cursor.fetchall()

        messages = []
        for m in msg_rows:
            messages.append(
                {
                    "id": m["id"],
                    "conversation_id": m["conversation_id"],
                    "role": m["role"],
                    "content": m["content"],
                    "tool_calls": json.loads(m["tool_calls_json"] or "[]"),
                    "charts": json.loads(m["charts_json"] or "[]"),
                    "metadata": json.loads(m["metadata_json"] or "{}"),
                    "created_at": m["created_at"],
                }
            )
        conv = dict(conv_row)
        conv["message_count"] = len(messages)
        conv["messages"] = messages
        return conv

    async def rename_conversation(self, conversation_id: str, title: str) -> Optional[Dict[str, Any]]:
        now = utc_now_iso()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title, now, conversation_id),
            )
            await db.commit()
            if cursor.rowcount == 0:
                return None
        return await self.get_conversation(conversation_id)

    async def update_conversation_summary(self, conversation_id: str, summary: str) -> None:
        now = utc_now_iso()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE conversations SET summary = ?, updated_at = ? WHERE id = ?",
                (summary, now, conversation_id),
            )
            await db.commit()

    async def delete_conversation(self, conversation_id: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA foreign_keys=ON;")
            cursor = await db.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
            await db.commit()
            return cursor.rowcount > 0

    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        tool_calls: Optional[List[Dict[str, Any]]] = None,
        charts: Optional[List[Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        msg_id = str(uuid.uuid4())
        now = utc_now_iso()
        tool_calls_json = json.dumps(tool_calls or [])
        charts_json = json.dumps(charts or [])
        metadata_json = json.dumps(metadata or {})
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA foreign_keys=ON;")
            await db.execute(
                """
                INSERT INTO messages (
                    id, conversation_id, role, content,
                    tool_calls_json, charts_json, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (msg_id, conversation_id, role, content, tool_calls_json, charts_json, metadata_json, now),
            )
            await db.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
            await db.commit()
        return {
            "id": msg_id,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "tool_calls": tool_calls or [],
            "charts": charts or [],
            "metadata": metadata or {},
            "created_at": now,
        }

    async def delete_last_assistant_message(self, conversation_id: str) -> Optional[str]:
        """Delete the trailing assistant message (used for Regenerate) and return last user message content."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT id, role, content FROM messages WHERE conversation_id = ? ORDER BY created_at DESC LIMIT 2",
                (conversation_id,),
            ) as cursor:
                rows = await cursor.fetchall()
            if not rows:
                return None
            if rows[0]["role"] == "assistant":
                await db.execute("DELETE FROM messages WHERE id = ?", (rows[0]["id"],))
                await db.commit()
                if len(rows) > 1 and rows[1]["role"] == "user":
                    return rows[1]["content"]
            elif rows[0]["role"] == "user":
                return rows[0]["content"]
            return None

    # --- LLM Provider CRUD ---

    async def list_providers(self) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM llm_providers ORDER BY is_active DESC, name ASC") as cursor:
                rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def get_provider(self, provider_id: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM llm_providers WHERE id = ?", (provider_id,)) as cursor:
                row = await cursor.fetchone()
        return dict(row) if row else None

    async def get_active_provider(self) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM llm_providers WHERE is_active = 1 LIMIT 1") as cursor:
                row = await cursor.fetchone()
            if not row:
                async with db.execute("SELECT * FROM llm_providers LIMIT 1") as cursor:
                    row = await cursor.fetchone()
        return dict(row) if row else None

    async def upsert_provider(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        pid = payload.get("id") or payload["name"].lower().replace(" ", "-")
        now = utc_now_iso()
        activate = bool(payload.get("activate", True))

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT api_key FROM llm_providers WHERE id = ?", (pid,)) as cursor:
                existing = await cursor.fetchone()

            api_key_to_store = payload.get("api_key")
            if api_key_to_store is None or api_key_to_store == "":
                api_key_to_store = existing["api_key"] if existing else ""

            if activate:
                await db.execute("UPDATE llm_providers SET is_active = 0")

            if existing:
                await db.execute(
                    """
                    UPDATE llm_providers
                    SET name = ?, provider_type = ?, base_url = ?, api_key = ?,
                        model = ?, temperature = ?, max_tokens = ?,
                        supports_native_tools = ?, is_active = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        payload["name"],
                        payload["provider_type"],
                        payload["base_url"],
                        api_key_to_store,
                        payload["model"],
                        payload["temperature"],
                        payload["max_tokens"],
                        1 if payload.get("supports_native_tools", True) else 0,
                        1 if activate else 0,
                        now,
                        pid,
                    ),
                )
            else:
                await db.execute(
                    """
                    INSERT INTO llm_providers (
                        id, name, provider_type, base_url, api_key, model,
                        temperature, max_tokens, supports_native_tools, is_active, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        payload["name"],
                        payload["provider_type"],
                        payload["base_url"],
                        api_key_to_store,
                        payload["model"],
                        payload["temperature"],
                        payload["max_tokens"],
                        1 if payload.get("supports_native_tools", True) else 0,
                        1 if activate else 0,
                        now,
                    ),
                )
            await db.commit()
        result = await self.get_provider(pid)
        assert result is not None
        return result

    async def set_active_provider(self, provider_id: str, model: Optional[str] = None) -> Optional[Dict[str, Any]]:
        now = utc_now_iso()
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT id FROM llm_providers WHERE id = ?", (provider_id,)) as cursor:
                if not await cursor.fetchone():
                    return None
            await db.execute("UPDATE llm_providers SET is_active = 0")
            if model:
                await db.execute(
                    "UPDATE llm_providers SET is_active = 1, model = ?, updated_at = ? WHERE id = ?",
                    (model, now, provider_id),
                )
            else:
                await db.execute(
                    "UPDATE llm_providers SET is_active = 1, updated_at = ? WHERE id = ?",
                    (now, provider_id),
                )
            await db.commit()
        return await self.get_provider(provider_id)

    async def set_preference(self, key: str, value: str) -> None:
        now = utc_now_iso()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO user_preferences (key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, now),
            )
            await db.commit()

    async def get_preferences(self) -> Dict[str, str]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT key, value FROM user_preferences") as cursor:
                rows = await cursor.fetchall()
        return {r["key"]: r["value"] for r in rows}
