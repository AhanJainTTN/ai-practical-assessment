from datetime import datetime, timezone
from app.assistant.graph.workflow import AssistantWorkflow
from app.assistant.rag.retriever import RetrievedChunk
from app.assistant.service import AssistantService
from app.tickets.models import Ticket


class StubRetriever:
    def __init__(self, chunks=None, relevant=True):
        self.chunks = chunks or []
        self.relevant = relevant

    def retrieve(self, query: str, top_k=None):
        return self.chunks

    def has_relevant_context(self, chunks):
        return self.relevant and bool(chunks)


class StubLlm:
    def generate(self, system_instruction: str, user_content: str) -> str:
        if "Retrieved knowledge:" in user_content:
            start = user_content.find("Retrieved knowledge:")
            end = user_content.find("Question:")
            if end > start:
                return user_content[start:end].strip()
        return user_content


class StubMcp:
    def __init__(self, responses=None, fail=False):
        self.responses = responses or {}
        self.fail = fail
        self.calls = []

    def call(self, tool_name: str, acting_user_id: int, arguments: dict):
        self.calls.append((tool_name, acting_user_id, arguments))
        if self.fail:
            raise RuntimeError("mcp down")
        key = (tool_name, tuple(sorted(arguments.items())))
        if key in self.responses:
            return self.responses[key]
        return {"ok": False, "error": "not configured", "code": "test"}


def test_rag_miss_returns_unavailable(db_session, seed_users):
    workflow = AssistantWorkflow(
        db_session,
        retriever=StubRetriever(chunks=[], relevant=False),
        mcp=StubMcp(),
    )
    result = workflow.run(
        {
            "message": "What is the moon made of?",
            "acting_user_id": seed_users["requester"].id,
            "history": [],
            "pending_action": None,
        },
    )
    assert "not available in the knowledge base" in result["reply"].lower()


def test_mcp_get_ticket_forbidden(db_session, seed_users):
    agent = seed_users["agent"]
    ticket = Ticket(
        title="Bob ticket",
        description="private",
        priority="Low",
        status="Open",
        created_by=agent.id,
        assigned_to=None,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db_session.add(ticket)
    db_session.commit()

    workflow = AssistantWorkflow(
        db_session,
        retriever=StubRetriever(),
        mcp=StubMcp(),
    )
    result = workflow.run(
        {
            "message": "What is the status of ticket #{}?".format(ticket.id),
            "acting_user_id": seed_users["requester"].id,
            "history": [],
            "pending_action": None,
        },
    )
    assert "could not retrieve" in result["reply"].lower() or "not authorized" in result["reply"].lower()


def test_comment_with_ticket_id_asks_confirmation(db_session, seed_users):
    workflow = AssistantWorkflow(
        db_session,
        retriever=StubRetriever(),
        mcp=StubMcp(),
    )
    result = workflow.run(
        {
            "message": "Add a comment to ticket #1: I still cannot access it",
            "acting_user_id": seed_users["requester"].id,
            "history": [],
            "pending_action": None,
        },
    )
    assert result.get("pending_action", {}).get("type") == "add_ticket_comment"
    assert result["pending_action"]["comment"] == "I still cannot access it"
    assert "yes" in result["reply"].lower()


def test_create_requires_confirmation(db_session, seed_users):
    workflow = AssistantWorkflow(
        db_session,
        retriever=StubRetriever(),
        mcp=StubMcp(),
    )
    result = workflow.run(
        {
            "message": "Create a ticket for an issue with login",
            "acting_user_id": seed_users["requester"].id,
            "history": [],
            "pending_action": None,
        },
    )
    assert result.get("pending_action") is not None
    assert "yes" in result["reply"].lower()


def test_create_colon_uses_subject_as_title(db_session, seed_users):
    workflow = AssistantWorkflow(
        db_session,
        retriever=StubRetriever(),
        mcp=StubMcp(),
    )
    result = workflow.run(
        {
            "message": "Create a new ticket: Chatbot UI revamp",
            "acting_user_id": seed_users["requester"].id,
            "history": [],
            "pending_action": None,
        },
    )
    pending = result["pending_action"]
    assert pending["title"] == "Chatbot UI revamp"
    assert "Chatbot UI revamp" in pending["description"]


def test_pending_create_priority_amendment(db_session, seed_users):
    workflow = AssistantWorkflow(
        db_session,
        retriever=StubRetriever(),
        mcp=StubMcp(),
    )
    pending = {
        "type": "create_ticket",
        "title": "Chatbot UI revamp",
        "description": "Chatbot UI revamp",
        "priority": "Medium",
    }
    result = workflow.run(
        {
            "message": "priority should be low",
            "acting_user_id": seed_users["requester"].id,
            "history": [],
            "pending_action": pending,
        },
    )
    assert result["pending_action"]["priority"] == "Low"
    assert "Low" in result["reply"]


def test_sla_policy_uses_rag(db_session, seed_users):
    chunks = [
        RetrievedChunk(
            text="High priority targets 30 minute response for widespread impact.",
            source_file="02_priority_and_sla.md",
            heading="Priority",
            distance=0.2,
        ),
    ]
    workflow = AssistantWorkflow(
        db_session,
        retriever=StubRetriever(chunks=chunks, relevant=True),
        llm=StubLlm(),
        mcp=StubMcp(),
    )
    result = workflow.run(
        {
            "message": "What is your ticket resolution or SLA policy?",
            "acting_user_id": seed_users["requester"].id,
            "history": [],
            "pending_action": None,
        },
    )
    assert result.get("sources")
    reply_lower = result["reply"].lower()
    assert "30" in reply_lower and "minute" in reply_lower


def test_chat_api_persists_conversation(client, seed_users, monkeypatch):
    from app.assistant.graph.workflow import AssistantWorkflow

    def fake_run(self, state):
        return {"reply": "Automated reply.", "sources": [], "pending_action": None}

    monkeypatch.setattr(AssistantWorkflow, "run", fake_run)

    response = client.post(
        "/api/assistant/chat",
        json={
            "message": "hello",
            "actingUserId": seed_users["requester"].id,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "Automated reply."
    assert body["conversationId"] >= 1