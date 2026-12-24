import json

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.assistant.agent import AssistantAgent
from app.assistant.llm import GeminiClient, GeminiUnavailable
from app.assistant.memory.repository import ConversationRepository
from app.assistant.memory.summarize import (
    build_history_with_summary,
    maybe_summarize_conversation,
)
from app.assistant.mcp.client import McpClientProtocol, McpClientUnavailable
from app.assistant.models import AssistantConversation
from app.assistant.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationDetail,
    ConversationListItem,
    ConversationMessageOut,
    SourceRef,
)
from app.core.config import settings
from app.users.repository import UserRepository

_PREVIEW_MAX = 80
_SNIPPET_MAX = 100


def mcp_from_request(request: Request) -> McpClientProtocol:
    client = getattr(request.app.state, "mcp", None)
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Ticket MCP server is not available.",
        )
    return client


def _truncate(text: str, max_len: int) -> str:
    text = text.strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _message_to_out(row) -> ConversationMessageOut:
    sources: list[SourceRef] = []
    if row.metadata_json:
        try:
            meta = json.loads(row.metadata_json)
            for src in meta.get("sources") or []:
                sources.append(
                    SourceRef(
                        source_file=src.get("source_file", "unknown"),
                        heading=src.get("heading", ""),
                    ),
                )
        except json.JSONDecodeError:
            pass
    return ConversationMessageOut(
        role=row.role,
        content=row.content,
        created_at=row.created_at,
        sources=sources,
    )


class AssistantService:
    def __init__(
        self,
        db: Session,
        *,
        mcp: McpClientProtocol | None = None,
        agent: AssistantAgent | None = None,
        gemini: GeminiClient | None = None,
    ) -> None:
        self.db = db
        self.mcp = mcp
        self.gemini = gemini or GeminiClient()
        self.agent = agent or AssistantAgent(gemini=self.gemini)
        self.users = UserRepository(db)
        self.conversations = ConversationRepository(db)

    def _require_user(self, acting_user_id: int) -> None:
        if self.users.get_by_id(acting_user_id) is None:
            raise HTTPException(status_code=422, detail="actingUserId is invalid")

    def _require_conversation(
        self,
        acting_user_id: int,
        conversation_id: int,
    ) -> AssistantConversation:
        self._require_user(acting_user_id)
        conversation = self.conversations.get_conversation(conversation_id)
        if conversation is None:
            raise HTTPException(status_code=404, detail="conversation not found")
        if conversation.acting_user_id != acting_user_id:
            raise HTTPException(
                status_code=403,
                detail="conversation does not belong to this user",
            )
        return conversation

    def list_conversations(self, acting_user_id: int) -> list[ConversationListItem]:
        self._require_user(acting_user_id)
        rows = self.conversations.list_for_user(acting_user_id)
        items: list[ConversationListItem] = []
        for conv in rows:
            preview_raw = self.conversations.first_user_message_content(conv.id) or ""
            preview = _truncate(preview_raw, _PREVIEW_MAX) or "(No messages)"
            snippet = (
                _truncate(conv.summary, _SNIPPET_MAX)
                if conv.summary
                else None
            )
            items.append(
                ConversationListItem(
                    conversation_id=conv.id,
                    updated_at=conv.updated_at,
                    preview=preview,
                    pending_confirmation=self.conversations.get_pending_action(conv.id)
                    is not None,
                    summary_snippet=snippet,
                ),
            )
        return items

    def get_conversation(self, acting_user_id: int, conversation_id: int) -> ConversationDetail:
        conversation = self._require_conversation(acting_user_id, conversation_id)
        messages = [
            _message_to_out(row)
            for row in self.conversations.list_messages(conversation_id)
        ]
        return ConversationDetail(
            conversation_id=conversation.id,
            summary=conversation.summary,
            pending_confirmation=self.conversations.get_pending_action(conversation.id)
            is not None,
            messages=messages,
        )

    async def chat(self, payload: ChatRequest) -> ChatResponse:
        if not payload.message.strip():
            raise HTTPException(status_code=422, detail="message is required")
        if not self.gemini.available:
            raise HTTPException(
                status_code=503,
                detail="The assistant is not available right now.",
            )
        if self.mcp is None:
            raise HTTPException(
                status_code=503,
                detail="Ticket MCP server is not available.",
            )
        self._require_user(payload.acting_user_id)

        conversation = (
            self.conversations.get_conversation(payload.conversation_id)
            if payload.conversation_id
            else None
        )
        if payload.conversation_id and conversation is None:
            raise HTTPException(status_code=404, detail="conversation not found")
        if conversation and conversation.acting_user_id != payload.acting_user_id:
            raise HTTPException(status_code=403, detail="conversation does not belong to this user")

        if conversation is None:
            conversation = self.conversations.create_conversation(payload.acting_user_id)

        self.conversations.add_message(conversation.id, "user", payload.message)

        history_rows = self.conversations.list_messages(conversation.id)
        history = [
            {"role": row.role, "content": row.content}
            for row in history_rows[:-1]
        ][-settings.assistant_max_recent_messages :]
        history = build_history_with_summary(summary=conversation.summary, history_rows=history)

        pending_action = self.conversations.get_pending_action(conversation.id)

        try:
            result = await self.agent.run_turn(
                message=payload.message,
                acting_user_id=payload.acting_user_id,
                history=history,
                pending_action=pending_action,
                mcp=self.mcp,
            )
        except GeminiUnavailable as exc:
            raise HTTPException(status_code=503, detail=exc.user_message) from exc
        except McpClientUnavailable as exc:
            raise HTTPException(status_code=503, detail=exc.user_message) from exc

        reply = result.reply or "I could not generate a response."
        sources = [
            SourceRef(source_file=src["source_file"], heading=src.get("heading", ""))
            for src in result.sources
        ]
        new_pending = result.pending_action
        self.conversations.set_pending_action(conversation.id, new_pending)

        self.conversations.add_message(
            conversation.id,
            "assistant",
            reply,
            metadata={"sources": [s.model_dump() for s in sources]},
        )

        maybe_summarize_conversation(
            self.db,
            conversation_id=conversation.id,
            gemini=self.gemini,
        )

        return ChatResponse(
            conversation_id=conversation.id,
            reply=reply,
            sources=sources,
            pending_confirmation=new_pending is not None,
        )