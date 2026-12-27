from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.assistant.graph.workflow import AssistantWorkflow
from app.assistant.llm import GeminiClient
from app.assistant.memory.repository import ConversationRepository
from app.assistant.mcp.client import InProcessMcpClient, McpClientUnavailable
from app.assistant.rag.retriever import KnowledgeRetriever
from app.assistant.schemas import ChatRequest, ChatResponse, SourceRef
from app.core.config import settings
from app.users.repository import UserRepository


class AssistantService:
    def __init__(
        self,
        db: Session,
        *,
        workflow: AssistantWorkflow | None = None,
    ) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.conversations = ConversationRepository(db)
        self.workflow = workflow or AssistantWorkflow(
            db,
            retriever=KnowledgeRetriever(),
            llm=GeminiClient(),
            mcp=InProcessMcpClient(db),
        )

    def chat(self, payload: ChatRequest) -> ChatResponse:
        if not payload.message.strip():
            raise HTTPException(status_code=422, detail="message is required")
        if self.users.get_by_id(payload.acting_user_id) is None:
            raise HTTPException(status_code=422, detail="actingUserId is invalid")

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

        pending_action = self.conversations.get_pending_action(conversation.id)

        try:
            result = self.workflow.run(
                {
                    "message": payload.message,
                    "acting_user_id": payload.acting_user_id,
                    "history": history,
                    "pending_action": pending_action,
                },
            )
        except McpClientUnavailable as exc:
            reply = (
                "Ticket tools are temporarily unavailable. "
                f"I cannot complete that request right now. ({exc})"
            )
            self.conversations.add_message(conversation.id, "assistant", reply)
            return ChatResponse(
                conversation_id=conversation.id,
                reply=reply,
                sources=[],
                pending_confirmation=bool(pending_action),
            )

        reply = result.get("reply") or "I could not generate a response."
        sources = [
            SourceRef(source_file=src["source_file"], heading=src.get("heading", ""))
            for src in result.get("sources") or []
        ]
        new_pending = result.get("pending_action")
        self.conversations.set_pending_action(conversation.id, new_pending)

        self.conversations.add_message(
            conversation.id,
            "assistant",
            reply,
            metadata={"sources": [s.model_dump() for s in sources]},
        )

        return ChatResponse(
            conversation_id=conversation.id,
            reply=reply,
            sources=sources,
            pending_confirmation=new_pending is not None,
        )