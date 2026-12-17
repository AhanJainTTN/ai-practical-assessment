import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.assistant.mcp.client import McpClientUnavailable, mcp_stdio_lifespan
from app.assistant.models import AssistantConversation, AssistantMessage  # noqa: F401
from app.comments.models import Comment  # noqa: F401 — register SQLAlchemy mapper
from app.core.config import settings
from app.tickets.models import Ticket  # noqa: F401 — register SQLAlchemy mapper
from app.users.models import User  # noqa: F401 — register SQLAlchemy mapper

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.mcp = None
    try:
        async with mcp_stdio_lifespan() as client:
            app.state.mcp = client
            logger.info("MCP stdio client ready")
            yield
    except (McpClientUnavailable, OSError) as exc:
        logger.error("MCP server failed to start: %s", exc)
        yield
    except Exception:
        logger.exception("Unexpected error starting MCP server")
        yield
    finally:
        app.state.mcp = None


def create_app() -> FastAPI:
    app = FastAPI(title="Support Ticket Management API", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    return app


app = create_app()