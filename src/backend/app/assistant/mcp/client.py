import json
import shlex
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Protocol

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.core.config import settings


class McpClientUnavailable(Exception):
    def __init__(self, message: str, *, user_message: str | None = None) -> None:
        super().__init__(message)
        self.user_message = user_message or (
            "Ticket tools are temporarily unavailable. Please try again."
        )


class McpClientProtocol(Protocol):
    async def call_tool(
        self,
        tool_name: str,
        acting_user_id: int,
        arguments: dict[str, Any],
    ) -> dict[str, Any]: ...


class McpSessionClient:
    """Uses a persistent stdio ClientSession (from app lifespan)."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session

    async def call_tool(
        self,
        tool_name: str,
        acting_user_id: int,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:
        payload = dict(arguments)
        if tool_name != "search_knowledge_base":
            payload["acting_user_id"] = acting_user_id
        try:
            result = await self._session.call_tool(tool_name, payload)
        except Exception as exc:
            raise McpClientUnavailable(str(exc)) from exc
        if not result.content:
            return {"ok": False, "error": "Empty MCP response", "code": "mcp_empty"}
        block = result.content[0]
        text = block.text if hasattr(block, "text") else str(block)
        return json.loads(text)


@asynccontextmanager
async def mcp_stdio_lifespan() -> AsyncIterator[McpSessionClient]:
    cmd = settings.mcp_server_command
    parts = shlex.split(cmd)
    params = StdioServerParameters(command=parts[0], args=parts[1:])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as client_session:
            await client_session.initialize()
            yield McpSessionClient(client_session)