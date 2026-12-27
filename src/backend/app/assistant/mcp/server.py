"""MCP stdio server for support ticket tools. Run: uv run python -m app.assistant.mcp.server"""

from mcp.server.mcpserver import MCPServer

from app.assistant.mcp.handlers import TicketMcpHandlers
from app.core.database import SessionLocal

mcp = MCPServer("support-ticket-assistant")


@mcp.tool()
def get_ticket_details(ticket_id: int, acting_user_id: int) -> str:
    db = SessionLocal()
    try:
        return TicketMcpHandlers(db).get_ticket_details(acting_user_id, ticket_id)
    finally:
        db.close()


@mcp.tool()
def search_tickets(query: str, acting_user_id: int) -> str:
    db = SessionLocal()
    try:
        return TicketMcpHandlers(db).search_tickets(acting_user_id, query)
    finally:
        db.close()


@mcp.tool()
def create_ticket(title: str, description: str, priority: str, acting_user_id: int) -> str:
    db = SessionLocal()
    try:
        return TicketMcpHandlers(db).create_ticket(acting_user_id, title, description, priority)
    finally:
        db.close()


@mcp.tool()
def add_ticket_comment(ticket_id: int, comment: str, acting_user_id: int) -> str:
    db = SessionLocal()
    try:
        return TicketMcpHandlers(db).add_ticket_comment(acting_user_id, ticket_id, comment)
    finally:
        db.close()


@mcp.tool()
def update_ticket_status(ticket_id: int, status: str, acting_user_id: int) -> str:
    db = SessionLocal()
    try:
        return TicketMcpHandlers(db).update_ticket_status(acting_user_id, ticket_id, status)
    finally:
        db.close()


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()