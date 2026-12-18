"""MCP stdio server for support ticket tools. Run: uv run python -m app.assistant.mcp.server"""

from typing import Literal

from mcp.server.mcpserver import MCPServer

from app.assistant.mcp.handlers import AssistantMcpHandlers
from app.core.database import SessionLocal

mcp = MCPServer("support-ticket-assistant")


@mcp.tool()
def search_knowledge_base(query: str) -> str:
    db = SessionLocal()
    try:
        return AssistantMcpHandlers(db).search_knowledge_base(query)
    finally:
        db.close()


@mcp.tool()
def find_tickets(
    acting_user_id: int,
    ticket_id: int | None = None,
    query: str | None = None,
) -> str:
    db = SessionLocal()
    try:
        return AssistantMcpHandlers(db).find_tickets(acting_user_id, ticket_id, query)
    finally:
        db.close()


@mcp.tool()
def create_ticket(title: str, description: str, priority: str, acting_user_id: int) -> str:
    db = SessionLocal()
    try:
        return AssistantMcpHandlers(db).create_ticket(acting_user_id, title, description, priority)
    finally:
        db.close()


@mcp.tool()
def ticket_action(
    action: Literal["add_comment", "set_status", "update_fields"],
    ticket_id: int,
    acting_user_id: int,
    comment: str | None = None,
    status: str | None = None,
    title: str | None = None,
    description: str | None = None,
    priority: str | None = None,
) -> str:
    db = SessionLocal()
    try:
        return AssistantMcpHandlers(db).ticket_action(
            acting_user_id,
            action,
            ticket_id,
            comment=comment,
            status=status,
            title=title,
            description=description,
            priority=priority,
        )
    finally:
        db.close()


def _warmup_knowledge_index() -> None:
    """Load embedding model + Chroma once so the first chat tool call is not silent."""
    db = SessionLocal()
    try:
        AssistantMcpHandlers(db).search_knowledge_base("policy")
    finally:
        db.close()


def main() -> None:
    _warmup_knowledge_index()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()