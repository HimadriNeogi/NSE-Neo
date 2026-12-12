from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.chat import router as chat_router
from app.api.health import router as health_router
from app.api.settings import router as settings_router
from app.config import Settings, get_settings
from app.models.database import Database
from app.services.agent_service import AgentService
from app.services.conversation_service import ConversationService
from app.services.llm_service import LLMService
from app.services.mcp_manager import MCPManager
from app.utils.logging import setup_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    setup_logging(settings.log_level)

    db = Database(settings.database_path)
    await db.initialize(settings)
    app.state.db = db

    mcp_manager = MCPManager(settings)
    app.state.mcp_manager = mcp_manager

    # Discover tools from both official NSE MCP servers independently at startup
    if not getattr(app.state, "skip_mcp_startup", False):
        await mcp_manager.initialize_all()

    llm_service = LLMService()
    app.state.llm_service = llm_service

    conversation_service = ConversationService(db, settings)
    app.state.conversation_service = conversation_service

    agent_service = AgentService(
        settings=settings,
        db=db,
        mcp_manager=mcp_manager,
        llm_service=llm_service,
        conversation_service=conversation_service,
    )
    app.state.agent_service = agent_service

    logger.info("NSE Intelligence backend initialized on %s:%s", settings.host, settings.port)
    yield
    logger.info("NSE Intelligence backend shutting down.")


def create_app(custom_settings: Settings | None = None, skip_mcp_startup: bool = False) -> FastAPI:
    settings = custom_settings or get_settings()
    app = FastAPI(
        title="NSE Intelligence API",
        description="Personal Indian Stock Market AI Research Assistant powered by official NSE MCP servers.",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.skip_mcp_startup = skip_mcp_startup

    # Localhost and private LAN CORS for Vite dev server
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:4173",
            "http://localhost:4173",
        ],
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    app.include_router(health_router)
    app.include_router(settings_router)
    app.include_router(chat_router)

    @app.get("/")
    async def root():
        return {
            "service": "NSE Intelligence",
            "status": "running",
            "docs": "/docs",
        }

    return app


app = create_app()
