import json
import shlex
from contextlib import asynccontextmanager
from typing import AsyncIterator

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from sqlalchemy.orm import Session

from app.assistant.mcp.handlers import TicketMcpHandlers
from app.core.config import settings
from app.core.database import SessionLocal


class McpClientUnavailable(Exception):
    pass


class InProcessMcpClient:
    """Trusted executor: acting_user_id is always supplied by the assistant service."""

    def __init__(self, db: Session) -> None:
        self.handlers = TicketMcpHandlers(db)

    def call(self, tool_name: str, acting_user_id: int, arguments: dict) -> dict:
        mapping = {
            "get_ticket_details": lambda: self.handlers.get_ticket_details(
                acting_user_id, int(arguments["ticket_id"])
            ),
            "search_tickets": lambda: self.handlers.search_tickets(
                acting_user_id, str(arguments["query"])
            ),
            "create_ticket": lambda: self.handlers.create_ticket(
                acting_user_id,
                str(arguments["title"]),
                str(arguments["description"]),
                str(arguments["priority"]),
            ),
            "add_ticket_comment": lambda: self.handlers.add_ticket_comment(
                acting_user_id,
                int(arguments["ticket_id"]),
                str(arguments["comment"]),
            ),
            "update_ticket_status": lambda: self.handlers.update_ticket_status(
                acting_user_id,
                int(arguments["ticket_id"]),
                str(arguments["status"]),
            ),
        }
        if tool_name not in mapping:
            return {"ok": False, "error": f"Unknown tool {tool_name}", "code": "unknown_tool"}
        raw = mapping[tool_name]()
        return json.loads(raw)


class SubprocessMcpClient:
    def __init__(self) -> None:
        self._session: ClientSession | None = None
        self._stack = None

    @asynccontextmanager
    async def session(self) -> AsyncIterator[ClientSession]:
        cmd = settings.mcp_server_command
        parts = shlex.split(cmd)
        params = StdioServerParameters(command=parts[0], args=parts[1:])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client_session:
                await client_session.initialize()
                yield client_session

    async def call_async(
        self,
        tool_name: str,
        acting_user_id: int,
        arguments: dict,
    ) -> dict:
        payload = {**arguments, "acting_user_id": acting_user_id}
        try:
            async with self.session() as client_session:
                result = await client_session.call_tool(tool_name, payload)
                if result.content:
                    text = result.content[0].text if hasattr(result.content[0], "text") else str(result.content[0])
                    return json.loads(text)
                return {"ok": False, "error": "Empty MCP response", "code": "mcp_empty"}
        except Exception as exc:
            raise McpClientUnavailable(str(exc)) from exc


def mcp_client_for_db(db: Session) -> InProcessMcpClient:
    return InProcessMcpClient(db)


def mcp_db_session() -> Session:
    return SessionLocal()