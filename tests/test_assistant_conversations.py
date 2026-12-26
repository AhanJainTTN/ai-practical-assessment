from datetime import datetime, timezone

from app.assistant.llm import GeminiClient
from app.assistant.memory.repository import ConversationRepository
from app.assistant.memory.summarize import maybe_summarize_conversation
from app.assistant.models import AssistantConversation, AssistantMessage
from app.core.config import settings
from app.users.models import User


class StubGeminiSummarize(GeminiClient):
    def __init__(self) -> None:
        self.api_key = "stub"
        self.model = "stub"
        self._client = object()
        self.summarize_calls = 0

    @property
    def available(self) -> bool:
        return True

    def summarize_conversation(self, *, user_prompt: str, system_instruction: str) -> str:
        self.summarize_calls += 1
        return "Stub summary of older turns."


def _seed_conversation(db_session, customer: User, message_count: int) -> int:
    now = datetime.now(timezone.utc)
    conv = AssistantConversation(
        acting_user_id=customer.id,
        summary=None,
        summary_message_count=None,
        pending_action_json=None,
        created_at=now,
        updated_at=now,
    )
    db_session.add(conv)
    db_session.flush()
    for i in range(message_count):
        role = "user" if i % 2 == 0 else "assistant"
        db_session.add(
            AssistantMessage(
                conversation_id=conv.id,
                role=role,
                content=f"message {i}",
                metadata_json=None,
                created_at=now,
            ),
        )
    db_session.commit()
    return conv.id


def test_list_conversations_scoped_to_user(client, seed_users, db_session):
    customer = seed_users["customer"]
    staff = seed_users["staff"]
    _seed_conversation(db_session, customer, 2)
    _seed_conversation(db_session, staff, 2)

    list_customer = client.get(
        "/api/assistant/conversations",
        params={"actingUserId": customer.id},
    )
    assert list_customer.status_code == 200
    assert len(list_customer.json()) == 1


def test_get_conversation_forbidden_for_other_user(client, seed_users, db_session):
    customer = seed_users["customer"]
    staff = seed_users["staff"]
    conv_id = _seed_conversation(db_session, customer, 2)

    response = client.get(
        f"/api/assistant/conversations/{conv_id}",
        params={"actingUserId": staff.id},
    )
    assert response.status_code == 403


def test_get_conversation_returns_messages(client, seed_users, db_session):
    customer = seed_users["customer"]
    conv_id = _seed_conversation(db_session, customer, 4)

    response = client.get(
        f"/api/assistant/conversations/{conv_id}",
        params={"actingUserId": customer.id},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["conversationId"] == conv_id
    assert len(body["messages"]) == 4
    assert body["messages"][0]["role"] == "user"


def test_summarize_runs_over_threshold(db_session, seed_users, monkeypatch):
    customer = seed_users["customer"]
    conv_id = _seed_conversation(
        db_session,
        customer,
        settings.assistant_summarize_every_messages + settings.assistant_max_recent_messages + 1,
    )
    gemini = StubGeminiSummarize()
    maybe_summarize_conversation(db_session, conversation_id=conv_id, gemini=gemini)
    assert gemini.summarize_calls == 1
    repo = ConversationRepository(db_session)
    conv = repo.get_conversation(conv_id)
    assert conv is not None
    assert conv.summary is not None
    assert conv.summary_message_count is not None


def test_summarize_skips_until_every_n_new_messages(db_session, seed_users):
    customer = seed_users["customer"]
    total = settings.assistant_summarize_every_messages + settings.assistant_max_recent_messages + 1
    conv_id = _seed_conversation(db_session, customer, total)
    gemini = StubGeminiSummarize()
    maybe_summarize_conversation(db_session, conversation_id=conv_id, gemini=gemini)
    assert gemini.summarize_calls == 1

    # Add a few messages — not enough for refresh
    repo = ConversationRepository(db_session)
    now = datetime.now(timezone.utc)
    for i in range(3):
        db_session.add(
            AssistantMessage(
                conversation_id=conv_id,
                role="user",
                content="follow up",
                created_at=now,
            ),
        )
    db_session.commit()

    maybe_summarize_conversation(db_session, conversation_id=conv_id, gemini=gemini)
    assert gemini.summarize_calls == 1