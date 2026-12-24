import json
from datetime import datetime

from sqlalchemy.orm import Session

from app.assistant.models import AssistantConversation, AssistantMessage
from app.core.time import utcnow


class ConversationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_conversation(self, acting_user_id: int) -> AssistantConversation:
        now = utcnow()
        row = AssistantConversation(
            acting_user_id=acting_user_id,
            summary=None,
            summary_message_count=None,
            pending_action_json=None,
            created_at=now,
            updated_at=now,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def get_conversation(self, conversation_id: int) -> AssistantConversation | None:
        return self.db.get(AssistantConversation, conversation_id)

    def add_message(
        self,
        conversation_id: int,
        role: str,
        content: str,
        metadata: dict | None = None,
    ) -> AssistantMessage:
        conv = self.get_conversation(conversation_id)
        if conv is None:
            raise ValueError("conversation not found")
        now = utcnow()
        row = AssistantMessage(
            conversation_id=conversation_id,
            role=role,
            content=content,
            metadata_json=json.dumps(metadata) if metadata else None,
            created_at=now,
        )
        conv.updated_at = now
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_messages(self, conversation_id: int) -> list[AssistantMessage]:
        return (
            self.db.query(AssistantMessage)
            .filter(AssistantMessage.conversation_id == conversation_id)
            .order_by(AssistantMessage.created_at.asc(), AssistantMessage.id.asc())
            .all()
        )

    def list_for_user(self, acting_user_id: int, limit: int = 50) -> list[AssistantConversation]:
        return (
            self.db.query(AssistantConversation)
            .filter(AssistantConversation.acting_user_id == acting_user_id)
            .order_by(AssistantConversation.updated_at.desc())
            .limit(limit)
            .all()
        )

    def first_user_message_content(self, conversation_id: int) -> str | None:
        row = (
            self.db.query(AssistantMessage)
            .filter(
                AssistantMessage.conversation_id == conversation_id,
                AssistantMessage.role == "user",
            )
            .order_by(AssistantMessage.created_at.asc(), AssistantMessage.id.asc())
            .first()
        )
        return row.content if row else None

    def set_summary(
        self,
        conversation_id: int,
        summary: str,
        *,
        message_count: int,
    ) -> None:
        conv = self.get_conversation(conversation_id)
        if conv is None:
            return
        conv.summary = summary
        conv.summary_message_count = message_count
        conv.updated_at = utcnow()
        self.db.commit()

    def get_pending_action(self, conversation_id: int) -> dict | None:
        conv = self.get_conversation(conversation_id)
        if conv is None or not conv.pending_action_json:
            return None
        return json.loads(conv.pending_action_json)

    def set_pending_action(self, conversation_id: int, action: dict | None) -> None:
        conv = self.get_conversation(conversation_id)
        if conv is None:
            return
        conv.pending_action_json = json.dumps(action) if action else None
        conv.updated_at = utcnow()
        self.db.commit()