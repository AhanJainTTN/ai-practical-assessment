import re
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.assistant.graph.intent import (
    amend_create_pending,
    extract_comment_body,
    extract_create_ticket_body,
    extract_ticket_id,
    is_affirmative,
    is_comment_intent,
    is_create_intent,
    is_follow_up_update,
    is_negative,
    is_policy_question,
    is_status_change_intent,
    is_ticket_attribute_question,
    is_ticket_lookup,
    parse_priority_from_text,
)
from app.assistant.llm import DEFAULT_SYSTEM, GeminiClient
from app.assistant.mcp.client import InProcessMcpClient
from app.assistant.rag.retriever import KnowledgeRetriever


class AgentState(TypedDict, total=False):
    message: str
    acting_user_id: int
    history: list[dict]
    pending_action: dict | None
    reply: str
    sources: list[dict]
    tool_error: str | None


class AssistantWorkflow:
    def __init__(
        self,
        db: Session,
        *,
        retriever: KnowledgeRetriever | None = None,
        llm: GeminiClient | None = None,
        mcp: InProcessMcpClient | None = None,
    ) -> None:
        self.db = db
        self.retriever = retriever or KnowledgeRetriever()
        self.llm = llm or GeminiClient()
        self.mcp = mcp or InProcessMcpClient(db)
        self._graph = self._build()

    def _build(self):
        graph = StateGraph(AgentState)
        graph.add_node("run", self._run_node)
        graph.add_edge(START, "run")
        graph.add_edge("run", END)
        return graph.compile()

    def run(self, state: AgentState) -> AgentState:
        return self._graph.invoke(state)

    def _run_node(self, state: AgentState) -> AgentState:
        message = state["message"]
        acting_user_id = state["acting_user_id"]
        history = state.get("history") or []
        pending = state.get("pending_action")

        if pending:
            if is_affirmative(message):
                result = self._execute_pending(pending, acting_user_id)
                state["reply"] = result
                state["pending_action"] = None
                return state
            if is_negative(message):
                state["reply"] = "Understood — I have not made any changes."
                state["pending_action"] = None
                return state
            amended = amend_create_pending(pending, message)
            if amended:
                state["pending_action"] = amended
                state["reply"] = self._create_confirmation_reply(amended)
                return state

        if pending and pending.get("type") == "create_ticket":
            state["reply"] = (
                "Please confirm the ticket, adjust priority/title/description, "
                "or reply **yes** to confirm / **no** to cancel.\n\n"
                + self._create_confirmation_reply(pending)
            )
            return state

        if is_policy_question(message) and not is_ticket_lookup(message):
            return self._answer_rag(state)

        if is_create_intent(message):
            return self._plan_create(state, message)

        if is_comment_intent(message):
            return self._plan_comment(state, message, history)

        if is_status_change_intent(message):
            return self._plan_status_change(state, message)

        if (
            is_ticket_lookup(message)
            or is_follow_up_update(message)
            or is_ticket_attribute_question(message)
        ):
            return self._lookup_ticket(state, message, history)

        return self._answer_rag(state)

    def _answer_rag(self, state: AgentState) -> AgentState:
        chunks = self.retriever.retrieve(state["message"])
        relevant = self.retriever.has_relevant_context(chunks)
        sources = [
            {"source_file": c.source_file, "heading": c.heading}
            for c in chunks[:3]
        ]
        state["sources"] = sources

        if not relevant:
            state["reply"] = (
                "That information is not available in the knowledge base. "
                "I cannot answer from documentation alone."
            )
            return state

        context = "\n\n---\n\n".join(chunk.text for chunk in chunks)
        user_prompt = (
            f"Retrieved knowledge:\n{context}\n\n"
            f"Question: {state['message']}\n"
            "Answer using only the retrieved knowledge. Mention source document names when helpful."
        )
        state["reply"] = self.llm.generate(DEFAULT_SYSTEM, user_prompt)
        return state

    def _lookup_ticket(self, state: AgentState, message: str, history: list[dict]) -> AgentState:
        ticket_id = extract_ticket_id(message)
        if ticket_id is None:
            for item in reversed(history):
                ticket_id = extract_ticket_id(item.get("content", ""))
                if ticket_id:
                    break
        if ticket_id is None:
            search_result = self.mcp.call(
                "search_tickets",
                state["acting_user_id"],
                {"query": message},
            )
            if search_result.get("ok") and search_result.get("data"):
                data = search_result["data"]
                if len(data) == 1:
                    ticket_id = data[0]["id"]
                else:
                    lines = [f"- #{row['id']}: {row['title']} ({row['status']})" for row in data[:5]]
                    state["reply"] = "I found multiple tickets:\n" + "\n".join(lines)
                    return state
        if ticket_id is None:
            state["reply"] = "Which ticket should I check? Please provide a ticket number."
            return state

        result = self.mcp.call(
            "get_ticket_details",
            state["acting_user_id"],
            {"ticket_id": ticket_id},
        )
        if not result.get("ok"):
            state["reply"] = f"I could not retrieve that ticket: {result.get('error', 'unknown error')}."
            state["tool_error"] = result.get("code")
            return state

        detail = result["data"]
        if is_ticket_attribute_question(message):
            creator = detail.get("createdBy") or detail.get("created_by") or {}
            assignee = detail.get("assignedTo") or detail.get("assigned_to")
            lower = message.lower()
            if any(token in lower for token in ("assign", "assignee")):
                if assignee:
                    state["reply"] = (
                        f"Ticket #{detail['id']} is assigned to "
                        f"{assignee.get('name', 'unknown')} ({assignee.get('email', '')})."
                    )
                else:
                    state["reply"] = f"Ticket #{detail['id']} is not assigned to anyone."
                return state
            state["reply"] = (
                f"Ticket #{detail['id']} was created by "
                f"{creator.get('name', 'unknown')} ({creator.get('email', '')})."
            )
            return state

        state["reply"] = (
            f"Ticket #{detail['id']} — {detail['title']}\n"
            f"Status: {detail['status']}, Priority: {detail['priority']}\n"
            f"Description: {detail['description']}"
        )
        return state

    def _plan_create(self, state: AgentState, message: str) -> AgentState:
        title, description, priority = self._parse_create_fields(message)
        if not title or not description:
            state["reply"] = (
                "I can create a ticket. Please confirm title, description, and priority "
                "(Low, Medium, or High)."
            )
            return state

        dup_query = title.split()[0] if title else description[:30]
        search = self.mcp.call(
            "search_tickets",
            state["acting_user_id"],
            {"query": dup_query},
        )
        dup_note = ""
        if search.get("ok") and search.get("data"):
            dup_note = " I found similar existing ticket(s): " + ", ".join(
                f"#{row['id']}" for row in search["data"][:3]
            )

        action = {
            "type": "create_ticket",
            "title": title,
            "description": description,
            "priority": priority,
        }
        state["pending_action"] = action
        state["reply"] = self._create_confirmation_reply(action, dup_note=dup_note)
        return state

    def _create_confirmation_reply(self, action: dict, dup_note: str = "") -> str:
        return (
            f"I will create a ticket:{dup_note}\n"
            f"- Title: {action['title']}\n"
            f"- Description: {action['description']}\n"
            f"- Priority: {action['priority']}\n"
            "Reply **yes** to confirm or **no** to cancel."
        )

    def _plan_comment(self, state: AgentState, message: str, history: list[dict]) -> AgentState:
        ticket_id = extract_ticket_id(message)
        if ticket_id is None:
            for item in reversed(history):
                ticket_id = extract_ticket_id(item.get("content", ""))
                if ticket_id:
                    break
        comment = extract_comment_body(message)
        if ticket_id is None:
            state["reply"] = "Which ticket should I comment on? Please provide the ticket number and comment."
            return state
        action = {"type": "add_ticket_comment", "ticket_id": ticket_id, "comment": comment}
        state["pending_action"] = action
        state["reply"] = (
            f"Add this comment to ticket #{ticket_id}?\n\"{comment}\"\n"
            "Reply **yes** to confirm or **no** to cancel."
        )
        return state

    def _plan_status_change(self, state: AgentState, message: str) -> AgentState:
        ticket_id = extract_ticket_id(message)
        if ticket_id is None:
            state["reply"] = "Please provide the ticket ID for the status change."
            return state
        lower = message.lower()
        if "cancel" in lower:
            target = "Cancelled"
        elif "close" in lower:
            target = "Closed"
        else:
            state["reply"] = "Do you want to cancel or close the ticket?"
            return state
        action = {"type": "update_ticket_status", "ticket_id": ticket_id, "status": target}
        state["pending_action"] = action
        state["reply"] = (
            f"Change ticket #{ticket_id} status to **{target}**? "
            "Reply **yes** to confirm or **no** to cancel."
        )
        return state

    def _execute_pending(self, pending: dict, acting_user_id: int) -> str:
        action_type = pending["type"]
        if action_type == "create_ticket":
            result = self.mcp.call(
                "create_ticket",
                acting_user_id,
                {
                    "title": pending["title"],
                    "description": pending["description"],
                    "priority": pending["priority"],
                },
            )
        elif action_type == "add_ticket_comment":
            result = self.mcp.call(
                "add_ticket_comment",
                acting_user_id,
                {"ticket_id": pending["ticket_id"], "comment": pending["comment"]},
            )
        elif action_type == "update_ticket_status":
            result = self.mcp.call(
                "update_ticket_status",
                acting_user_id,
                {"ticket_id": pending["ticket_id"], "status": pending["status"]},
            )
        else:
            return "Unknown pending action."

        if not result.get("ok"):
            return (
                f"The operation could not be completed: {result.get('error', 'unknown error')}. "
                "I will not claim it succeeded."
            )
        data = result.get("data", {})
        if action_type == "create_ticket":
            return f"Ticket #{data.get('id')} created successfully."
        if action_type == "add_ticket_comment":
            return f"Comment added to ticket #{pending['ticket_id']}."
        return f"Ticket #{pending['ticket_id']} status updated to {pending['status']}."

    def _parse_create_fields(self, message: str) -> tuple[str | None, str | None, str]:
        lower = message.lower()
        priority = parse_priority_from_text(message) or "Medium"
        if "all users" in lower or "outage" in lower:
            priority = "High"

        title, description = extract_create_ticket_body(message)
        if description is None:
            description = message
        if "login" in lower and not title:
            title = "Login issue"
        match = re.search(r'(?:title|for)\s+["“]?([^"”\n]+)', message, re.I)
        if match:
            title = match.group(1).strip()
        if not title:
            title = "Support request"
        return title, description, priority