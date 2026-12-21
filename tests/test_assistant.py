import asyncio
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from google.genai import types

from app.assistant.agent import AssistantAgent
from app.assistant.llm import FunctionCallSpec, GeminiTurn
from app.assistant.service import AssistantService
from app.tickets.models import Ticket
class StubGemini:
    def __init__(self, turns: list[GeminiTurn] | None = None) -> None:
        self.turns = list(turns or [])
        self.available = True

    def _next_turn(self) -> GeminiTurn:
        if self.turns:
            return self.turns.pop(0)
        return GeminiTurn(text="Stub assistant reply.")

    def generate_turn(
        self,
        contents: list[types.Content],
        tools: list[types.Tool],
        *,
        system_instruction: str,
    ) -> GeminiTurn:
        return self._next_turn()

    async def generate_turn_async(
        self,
        contents: list[types.Content],
        tools: list[types.Tool],
        *,
        system_instruction: str,
    ) -> GeminiTurn:
        return self._next_turn()


class StubMcp:
    def __init__(self, responses: dict | None = None) -> None:
        self.responses = responses or {}
        self.calls: list[tuple] = []

    async def call_tool(self, tool_name: str, acting_user_id: int, arguments: dict):
        self.calls.append((tool_name, acting_user_id, arguments))
        key = (tool_name, tuple(sorted(arguments.items())))
        if key in self.responses:
            return self.responses[key]
        if tool_name == "search_knowledge_base":
            return self.responses.get(
                "search_knowledge_base",
                {"ok": True, "data": {"relevant": False, "chunks": []}},
            )
        return {"ok": False, "error": "not configured", "code": "test"}


def _run(agent: AssistantAgent, state: dict, mcp: StubMcp):
    return asyncio.run(
        agent.run_turn(
            message=state["message"],
            acting_user_id=state["acting_user_id"],
            history=state.get("history") or [],
            pending_action=state.get("pending_action"),
            mcp=mcp,
        ),
    )


def test_kb_miss_when_not_relevant(db_session, seed_users):
    mcp = StubMcp(
        responses={
            "search_knowledge_base": {
                "ok": True,
                "data": {"relevant": False, "chunks": []},
            },
        },
    )
    gemini = StubGemini(
        [
            GeminiTurn(
                function_calls=[
                    FunctionCallSpec(name="search_knowledge_base", args={"query": "moon"}),
                ],
                model_content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                name="search_knowledge_base",
                                args={"query": "moon"},
                            ),
                        ),
                    ],
                ),
            ),
            GeminiTurn(text="That information is not available in the knowledge base."),
        ],
    )
    agent = AssistantAgent(gemini=gemini)
    result = _run(
        agent,
        {
            "message": "What is the moon made of?",
            "acting_user_id": seed_users["customer"].id,
            "history": [],
            "pending_action": None,
        },
        mcp,
    )
    assert "not available in the knowledge base" in result.reply.lower()


def test_find_ticket_forbidden(db_session, seed_users):
    staff_user = seed_users["staff"]
    ticket = Ticket(
        title="Bob ticket",
        description="private",
        priority="Low",
        status="Open",
        created_by=staff_user.id,
        assigned_to=None,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db_session.add(ticket)
    db_session.commit()

    tid = ticket.id
    mcp = StubMcp(
        responses={
            ("find_tickets", (("ticket_id", tid),)): {
                "ok": False,
                "error": "not authorized",
                "code": "forbidden",
            },
        },
    )
    gemini = StubGemini(
        [
            GeminiTurn(
                function_calls=[
                    FunctionCallSpec(name="find_tickets", args={"ticket_id": tid}),
                ],
                model_content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                name="find_tickets",
                                args={"ticket_id": tid},
                            ),
                        ),
                    ],
                ),
            ),
            GeminiTurn(text="I could not retrieve that ticket: not authorized."),
        ],
    )
    agent = AssistantAgent(gemini=gemini)
    result = _run(
        agent,
        {
            "message": f"What is the status of ticket #{tid}?",
            "acting_user_id": seed_users["customer"].id,
            "history": [],
            "pending_action": None,
        },
        mcp,
    )
    assert "not authorized" in result.reply.lower() or "could not retrieve" in result.reply.lower()


def test_ticket_action_stages_pending(db_session, seed_users):
    mcp = StubMcp()
    gemini = StubGemini(
        [
            GeminiTurn(
                function_calls=[
                    FunctionCallSpec(
                        name="ticket_action",
                        args={
                            "action": "add_comment",
                            "ticket_id": 1,
                            "comment": "I still cannot access it",
                        },
                    ),
                ],
                model_content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                name="ticket_action",
                                args={
                                    "action": "add_comment",
                                    "ticket_id": 1,
                                    "comment": "I still cannot access it",
                                },
                            ),
                        ),
                    ],
                ),
            ),
            GeminiTurn(text="Please reply yes to confirm the comment."),
        ],
    )
    agent = AssistantAgent(gemini=gemini)
    result = _run(
        agent,
        {
            "message": "Add a comment to ticket #1: I still cannot access it",
            "acting_user_id": seed_users["customer"].id,
            "history": [],
            "pending_action": None,
        },
        mcp,
    )
    assert result.pending_action
    assert result.pending_action["type"] == "ticket_action"
    assert result.pending_action["action"] == "add_comment"
    assert result.pending_action["comment"] == "I still cannot access it"
    assert not mcp.calls, "writes should not hit MCP before confirm"


def test_update_fields_stages_pending(db_session, seed_users):
    mcp = StubMcp()
    gemini = StubGemini(
        [
            GeminiTurn(
                function_calls=[
                    FunctionCallSpec(
                        name="ticket_action",
                        args={
                            "action": "update_fields",
                            "ticket_id": 7,
                            "priority": "High",
                        },
                    ),
                ],
            ),
            GeminiTurn(text="Reply yes to confirm the priority change."),
        ],
    )
    agent = AssistantAgent(gemini=gemini)
    result = _run(
        agent,
        {
            "message": "change ticket 7 priority to high",
            "acting_user_id": seed_users["customer"].id,
            "history": [],
            "pending_action": None,
        },
        mcp,
    )
    assert result.pending_action
    assert result.pending_action["type"] == "ticket_action"
    assert result.pending_action["action"] == "update_fields"
    assert result.pending_action["ticket_id"] == 7
    assert result.pending_action["priority"] == "High"
    assert not mcp.calls


def test_create_stages_pending(db_session, seed_users):
    mcp = StubMcp()
    gemini = StubGemini(
        [
            GeminiTurn(
                function_calls=[
                    FunctionCallSpec(
                        name="create_ticket",
                        args={
                            "title": "Login issue",
                            "description": "Cannot login",
                            "priority": "Medium",
                        },
                    ),
                ],
                model_content=types.Content(
                    role="model",
                    parts=[types.Part(function_call=types.FunctionCall(
                        name="create_ticket",
                        args={
                            "title": "Login issue",
                            "description": "Cannot login",
                            "priority": "Medium",
                        },
                    ))],
                ),
            ),
            GeminiTurn(text="Reply yes to confirm."),
        ],
    )
    agent = AssistantAgent(gemini=gemini)
    result = _run(
        agent,
        {
            "message": "Create a ticket for login",
            "acting_user_id": seed_users["customer"].id,
            "history": [],
            "pending_action": None,
        },
        mcp,
    )
    assert result.pending_action is not None
    assert "yes" in result.reply.lower()
    assert not mcp.calls


def test_pending_create_priority_amendment(db_session, seed_users):
    mcp = StubMcp()
    agent = AssistantAgent(gemini=StubGemini())
    pending = {
        "type": "create_ticket",
        "title": "Chatbot UI revamp",
        "description": "Chatbot UI revamp",
        "priority": "Medium",
    }
    result = _run(
        agent,
        {
            "message": "priority should be low",
            "acting_user_id": seed_users["customer"].id,
            "history": [],
            "pending_action": pending,
        },
        mcp,
    )
    assert result.pending_action["priority"] == "Low"
    assert "Low" in result.reply


def test_confirm_yes_calls_mcp(db_session, seed_users):
    mcp = StubMcp(
        responses={
            (
                "create_ticket",
                (
                    ("description", "Cannot login"),
                    ("priority", "Medium"),
                    ("title", "Login issue"),
                ),
            ): {"ok": True, "data": {"id": 99}},
        },
    )
    agent = AssistantAgent(gemini=StubGemini())
    pending = {
        "type": "create_ticket",
        "title": "Login issue",
        "description": "Cannot login",
        "priority": "Medium",
    }
    result = _run(
        agent,
        {
            "message": "yes",
            "acting_user_id": seed_users["customer"].id,
            "history": [],
            "pending_action": pending,
        },
        mcp,
    )
    assert result.pending_action is None
    assert "99" in result.reply
    assert len(mcp.calls) == 1
    assert mcp.calls[0][0] == "create_ticket"


def test_pending_reprompt_blocks_rag(db_session, seed_users):
    mcp = StubMcp()
    agent = AssistantAgent(gemini=StubGemini([GeminiTurn(text="should not run")]))
    pending = {
        "type": "ticket_action",
        "action": "add_comment",
        "ticket_id": 1,
        "comment": "test",
    }
    result = _run(
        agent,
        {
            "message": "What is the SLA?",
            "acting_user_id": seed_users["customer"].id,
            "history": [],
            "pending_action": pending,
        },
        mcp,
    )
    assert result.pending_action == pending
    assert "yes" in result.reply.lower()
    assert not mcp.calls


def test_chat_api_persists_conversation(client, seed_users, monkeypatch):
    async def fake_run_turn(self, **kwargs):
        from app.assistant.agent import AgentTurnResult

        return AgentTurnResult(reply="Automated reply.", sources=[], pending_action=None)

    monkeypatch.setattr(AssistantAgent, "run_turn", fake_run_turn)

    response = client.post(
        "/api/assistant/chat",
        json={
            "message": "hello",
            "actingUserId": seed_users["customer"].id,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "Automated reply."
    assert body["conversationId"] >= 1


def test_chat_returns_503_without_gemini_key(db_session, seed_users):
    from app.assistant.llm import GeminiClient
    from app.assistant.schemas import ChatRequest
    from fastapi import HTTPException

    stub_mcp = StubMcp()

    async def run():
        service = AssistantService(
            db_session,
            mcp=stub_mcp,
            gemini=GeminiClient(api_key=""),
        )
        try:
            await service.chat(
                ChatRequest(
                    message="hi",
                    acting_user_id=seed_users["customer"].id,
                    conversation_id=None,
                ),
            )
        except HTTPException as exc:
            return exc.status_code, exc.detail
        return 200, None

    status, detail = asyncio.run(run())
    assert status == 503
    assert "assistant" in str(detail).lower()
    assert "gemini" not in str(detail).lower()