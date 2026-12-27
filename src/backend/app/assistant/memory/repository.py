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

    def set_summary(self, conversation_id: int, summary: str) -> None:
        conv = self.get_conversation(conversation_id)
        if conv is None:
            return
        conv.summary = summary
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