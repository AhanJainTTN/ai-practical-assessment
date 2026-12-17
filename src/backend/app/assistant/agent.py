import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from google.genai import types

from app.assistant.confirm import (
    amend_create_pending,
    confirmation_reply,
    is_affirmative,
    is_negative,
    mcp_call_for_pending,
    success_reply,
)
from app.assistant.llm import DEFAULT_SYSTEM, FunctionCallSpec, GeminiClient, GeminiUnavailable
from app.assistant.mcp.client import McpClientProtocol, McpClientUnavailable
from app.assistant.tools.declarations import (
    PRIORITY_ENUM,
    TICKET_STATUS_ENUM,
    WRITE_TOOL_NAMES,
    gemini_tool_declarations,
)
from app.core.config import settings

logger = logging.getLogger(__name__)

GEMINI_CALL_TIMEOUT_SEC = 120.0
MCP_CALL_TIMEOUT_SEC = 90.0


@dataclass
class AgentTurnResult:
    reply: str
    sources: list[dict[str, str]] = field(default_factory=list)
    pending_action: dict[str, Any] | None = None


class AssistantAgent:
    def __init__(self, *, gemini: GeminiClient | None = None) -> None:
        self.gemini = gemini or GeminiClient()

    async def _gemini_turn(
        self,
        contents: list[types.Content],
        tools: list[types.Tool],
        *,
        step: int,
    ):
        try:
            logger.info("assistant gemini request start step=%s", step)
            if hasattr(self.gemini, "generate_turn_async"):
                coro = self.gemini.generate_turn_async(
                    contents,
                    tools,
                    system_instruction=DEFAULT_SYSTEM,
                )
            else:
                coro = asyncio.to_thread(
                    self.gemini.generate_turn,
                    contents,
                    tools,
                    system_instruction=DEFAULT_SYSTEM,
                )
            turn = await asyncio.wait_for(coro, timeout=GEMINI_CALL_TIMEOUT_SEC)
            logger.info(
                "assistant gemini request done step=%s tool_calls=%s",
                step,
                len(turn.function_calls),
            )
            return turn
        except asyncio.TimeoutError as exc:
            raise GeminiUnavailable(
                f"assistant llm timeout after {int(GEMINI_CALL_TIMEOUT_SEC)}s step={step}",
                user_message=(
                    "The assistant is taking longer than usual to respond. "
                    "Please try again in a moment."
                ),
            ) from exc

    async def _mcp_tool(self, mcp: McpClientProtocol, call: FunctionCallSpec, acting_user_id: int):
        try:
            return await asyncio.wait_for(
                mcp.call_tool(call.name, acting_user_id, call.args),
                timeout=MCP_CALL_TIMEOUT_SEC,
            )
        except asyncio.TimeoutError as exc:
            raise McpClientUnavailable(
                f"mcp timeout tool={call.name} after {int(MCP_CALL_TIMEOUT_SEC)}s",
                user_message=(
                    "Looking up ticket information is taking too long. Please try again."
                ),
            ) from exc

    async def run_turn(
        self,
        *,
        message: str,
        acting_user_id: int,
        history: list[dict[str, str]],
        pending_action: dict[str, Any] | None,
        mcp: McpClientProtocol,
    ) -> AgentTurnResult:
        if pending_action:
            return await self._handle_pending(
                message=message,
                acting_user_id=acting_user_id,
                pending=pending_action,
                mcp=mcp,
            )
        return await self._agent_loop(
            message=message,
            acting_user_id=acting_user_id,
            history=history,
            mcp=mcp,
        )

    async def _handle_pending(
        self,
        *,
        message: str,
        acting_user_id: int,
        pending: dict[str, Any],
        mcp: McpClientProtocol,
    ) -> AgentTurnResult:
        if is_affirmative(message):
            tool_name, args = mcp_call_for_pending(pending)
            try:
                result = await mcp.call_tool(tool_name, acting_user_id, args)
            except McpClientUnavailable as exc:
                raise exc
            if not result.get("ok"):
                err = result.get("error", "unknown error")
                return AgentTurnResult(
                    reply=(
                        f"The operation could not be completed: {err}. "
                        "I will not claim it succeeded."
                    ),
                    pending_action=None,
                )
            data = result.get("data") or {}
            return AgentTurnResult(
                reply=success_reply(pending, data if isinstance(data, dict) else {}),
                pending_action=None,
            )

        if is_negative(message):
            return AgentTurnResult(
                reply="Understood — I have not made any changes.",
                pending_action=None,
            )

        amended = amend_create_pending(pending, message)
        if amended:
            return AgentTurnResult(
                reply=confirmation_reply(amended),
                pending_action=amended,
            )

        return AgentTurnResult(
            reply=confirmation_reply(pending),
            pending_action=pending,
        )

    async def _agent_loop(
        self,
        *,
        message: str,
        acting_user_id: int,
        history: list[dict[str, str]],
        mcp: McpClientProtocol,
    ) -> AgentTurnResult:
        if not self.gemini.available:
            raise GeminiUnavailable(
                "assistant llm not configured",
                user_message="The assistant is not available right now.",
            )

        contents = _history_to_contents(history)
        contents.append(types.Content(role="user", parts=[types.Part(text=message)]))
        tools = gemini_tool_declarations()
        sources: list[dict[str, str]] = []
        pending_action: dict[str, Any] | None = None
        staged_this_turn = False

        for step in range(settings.assistant_max_tool_steps):
            turn = await self._gemini_turn(contents, tools, step=step + 1)
            if not turn.function_calls:
                if turn.text:
                    return AgentTurnResult(
                        reply=turn.text,
                        sources=sources,
                        pending_action=pending_action,
                    )
                return AgentTurnResult(
                    reply="I could not generate a response.",
                    sources=sources,
                    pending_action=pending_action,
                )

            if turn.model_content:
                contents.append(turn.model_content)

            response_parts: list[types.Part] = []
            for call in turn.function_calls:
                if call.name in WRITE_TOOL_NAMES:
                    err = _validate_write_call(call)
                    if err:
                        response_parts.append(
                            _function_response_part(call, {"ok": False, "error": err, "code": "invalid_arguments"}),
                        )
                        continue
                    pending_action = _pending_from_write_call(call)
                    staged_this_turn = True
                    response_parts.append(
                        _function_response_part(
                            call,
                            {
                                "ok": True,
                                "staged": True,
                                "awaiting_confirmation": True,
                                "pending_summary": pending_action,
                            },
                        ),
                    )
                else:
                    result = await self._mcp_tool(mcp, call, acting_user_id)
                    if call.name == "search_knowledge_base" and result.get("ok"):
                        data = result.get("data") or {}
                        for chunk in (data.get("chunks") or [])[:3]:
                            sources.append(
                                {
                                    "source_file": chunk.get("source_file", "unknown"),
                                    "heading": chunk.get("heading", ""),
                                },
                            )
                    response_parts.append(_function_response_part(call, result))

            contents.append(types.Content(role="user", parts=response_parts))

            if staged_this_turn and pending_action:
                final = await self._gemini_turn(contents, tools, step=step + 1)
                if final.text:
                    reply = final.text
                else:
                    reply = confirmation_reply(pending_action)
                return AgentTurnResult(
                    reply=reply,
                    sources=sources,
                    pending_action=pending_action,
                )

        raise GeminiUnavailable(
            "assistant exceeded max tool steps",
            user_message=(
                "This request needed too many steps. Try asking something simpler "
                "or split it into smaller questions."
            ),
        )


def _history_to_contents(history: list[dict[str, str]]) -> list[types.Content]:
    contents: list[types.Content] = []
    for item in history:
        role = item.get("role", "user")
        text = item.get("content", "")
        if not text:
            continue
        gemini_role = "model" if role == "assistant" else "user"
        contents.append(types.Content(role=gemini_role, parts=[types.Part(text=text)]))
    return contents


def _function_response_part(call: FunctionCallSpec, payload: dict[str, Any]) -> types.Part:
    return types.Part(
        function_response=types.FunctionResponse(
            name=call.name,
            response=payload,
            id=call.call_id,
        ),
    )


def _validate_write_call(call: FunctionCallSpec) -> str | None:
    if call.name == "create_ticket":
        title = call.args.get("title")
        desc = call.args.get("description")
        priority = call.args.get("priority")
        if not title or not str(title).strip():
            return "title is required"
        if not desc or not str(desc).strip():
            return "description is required"
        if priority not in PRIORITY_ENUM:
            return f"priority must be one of {', '.join(PRIORITY_ENUM)}"
        return None
    if call.name == "ticket_action":
        action = call.args.get("action")
        ticket_id = call.args.get("ticket_id")
        if action not in ("add_comment", "set_status", "update_fields"):
            return "action must be add_comment, set_status, or update_fields"
        if ticket_id is None:
            return "ticket_id is required"
        if action == "add_comment":
            comment = call.args.get("comment")
            if not comment or not str(comment).strip():
                return "comment is required for add_comment"
        if action == "set_status":
            status = call.args.get("status")
            if status not in TICKET_STATUS_ENUM:
                return f"status must be one of {', '.join(TICKET_STATUS_ENUM)}"
        if action == "update_fields":
            title = call.args.get("title")
            desc = call.args.get("description")
            priority = call.args.get("priority")
            has_title = title is not None and str(title).strip()
            has_desc = desc is not None and str(desc).strip()
            has_priority = priority is not None and str(priority).strip()
            if not (has_title or has_desc or has_priority):
                return "update_fields requires at least one of title, description, or priority"
            if has_priority and priority not in PRIORITY_ENUM:
                return f"priority must be one of {', '.join(PRIORITY_ENUM)}"
        return None
    return "unknown write tool"


def _pending_from_write_call(call: FunctionCallSpec) -> dict[str, Any]:
    if call.name == "create_ticket":
        return {
            "type": "create_ticket",
            "title": str(call.args["title"]).strip(),
            "description": str(call.args["description"]).strip(),
            "priority": call.args["priority"],
        }
    action = call.args["action"]
    pending: dict[str, Any] = {
        "type": "ticket_action",
        "action": action,
        "ticket_id": int(call.args["ticket_id"]),
    }
    if action == "add_comment":
        pending["comment"] = str(call.args.get("comment", "")).strip()
    elif action == "set_status":
        pending["status"] = call.args.get("status")
    elif action == "update_fields":
        if call.args.get("title") is not None and str(call.args["title"]).strip():
            pending["title"] = str(call.args["title"]).strip()
        if call.args.get("description") is not None and str(call.args["description"]).strip():
            pending["description"] = str(call.args["description"]).strip()
        if call.args.get("priority") is not None and str(call.args["priority"]).strip():
            pending["priority"] = str(call.args["priority"]).strip()
    return pending