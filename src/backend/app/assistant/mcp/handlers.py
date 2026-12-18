import json
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.assistant.rag.retriever import KnowledgeRetriever
from app.comments.schemas import CommentCreate
from app.comments.service import CommentService
from app.tickets.access import TicketAccessError, TicketAccessService
from app.tickets.schemas import TicketCreate, TicketUpdate
from app.tickets.service import TicketService

TicketActionKind = Literal["add_comment", "set_status", "update_fields"]
FIND_LIST_CAP = 10


class McpToolError(Exception):
    def __init__(self, message: str, code: str = "tool_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


def _ok(data: Any) -> str:
    return json.dumps({"ok": True, "data": data})


def _err(message: str, code: str = "error") -> str:
    return json.dumps({"ok": False, "error": message, "code": code})


class AssistantMcpHandlers:
    def __init__(self, db: Session, retriever: KnowledgeRetriever | None = None) -> None:
        self.db = db
        self.access = TicketAccessService(db)
        self.tickets = TicketService(db)
        self.comments = CommentService(db)
        self.retriever = retriever or KnowledgeRetriever()

    def search_knowledge_base(self, query: str) -> str:
        chunks = self.retriever.retrieve(query)
        relevant = self.retriever.has_relevant_context(chunks)
        payload = {
            "relevant": relevant,
            "chunks": [
                {
                    "text": chunk.text,
                    "source_file": chunk.source_file,
                    "heading": chunk.heading,
                }
                for chunk in chunks
            ],
        }
        return _ok(payload)

    def find_tickets(
        self,
        acting_user_id: int,
        ticket_id: int | None = None,
        query: str | None = None,
    ) -> str:
        has_id = ticket_id is not None
        has_query = bool(query and query.strip())
        if not has_id and not has_query:
            return _err("Provide ticket_id or query", code="invalid_arguments")

        if has_id:
            try:
                self.access.get_ticket_for_actor(acting_user_id, int(ticket_id))
                detail = self.tickets.get_ticket(acting_user_id, int(ticket_id))
                return _ok({"kind": "single", "ticket": detail.model_dump(mode="json")})
            except TicketAccessError as exc:
                return _err(exc.message, code="forbidden" if exc.status_code == 403 else "not_found")

        try:
            rows = self.access.search_tickets(acting_user_id, query.strip())
            tickets = [
                {
                    "id": ticket.id,
                    "title": ticket.title,
                    "status": ticket.status,
                    "priority": ticket.priority,
                }
                for ticket in rows[:FIND_LIST_CAP]
            ]
            if not tickets:
                return _ok({"kind": "empty", "tickets": []})
            message = None
            if len(rows) > 1:
                message = "Multiple matches; ask the user to specify a ticket id."
            return _ok({"kind": "list", "tickets": tickets, "message": message})
        except TicketAccessError as exc:
            return _err(exc.message, code="access_error")

    def create_ticket(
        self,
        acting_user_id: int,
        title: str,
        description: str,
        priority: str,
    ) -> str:
        try:
            payload = TicketCreate(
                title=title,
                description=description,
                priority=priority,
                created_by=acting_user_id,
                assigned_to=None,
            )
            created = self.tickets.create_ticket(acting_user_id, payload)
            return _ok(created.model_dump(mode="json"))
        except Exception as exc:
            return _err(str(exc), code="validation_error")

    def ticket_action(
        self,
        acting_user_id: int,
        action: TicketActionKind,
        ticket_id: int,
        comment: str | None = None,
        status: str | None = None,
        title: str | None = None,
        description: str | None = None,
        priority: str | None = None,
    ) -> str:
        if action == "add_comment":
            if not comment or not comment.strip():
                return _err("comment is required for add_comment", code="invalid_arguments")
            return self._add_ticket_comment(acting_user_id, ticket_id, comment.strip())
        if action == "set_status":
            if not status or not status.strip():
                return _err("status is required for set_status", code="invalid_arguments")
            return self._update_ticket_status(acting_user_id, ticket_id, status.strip())
        if action == "update_fields":
            return self._update_ticket_fields(
                acting_user_id,
                ticket_id,
                title=title,
                description=description,
                priority=priority,
            )
        return _err(f"Unknown action: {action}", code="invalid_arguments")

    def _add_ticket_comment(self, acting_user_id: int, ticket_id: int, comment: str) -> str:
        try:
            ticket = self.access.get_ticket_for_actor(acting_user_id, ticket_id)
            self.access.assert_can_modify(acting_user_id, ticket)
            created = self.comments.create_comment(
                acting_user_id,
                ticket_id,
                CommentCreate(message=comment, created_by=acting_user_id),
            )
            return _ok(created.model_dump(mode="json"))
        except TicketAccessError as exc:
            return _err(exc.message, code="forbidden" if exc.status_code == 403 else "not_found")

    def _update_ticket_status(self, acting_user_id: int, ticket_id: int, status: str) -> str:
        try:
            ticket = self.access.get_ticket_for_actor(acting_user_id, ticket_id)
            self.access.assert_can_modify(acting_user_id, ticket)
            updated = self.tickets.transition_ticket(acting_user_id, ticket_id, status)
            return _ok(updated.model_dump(mode="json"))
        except TicketAccessError as exc:
            return _err(exc.message, code="forbidden" if exc.status_code == 403 else "not_found")
        except Exception as exc:
            return _err(str(exc), code="transition_error")

    def _update_ticket_fields(
        self,
        acting_user_id: int,
        ticket_id: int,
        *,
        title: str | None = None,
        description: str | None = None,
        priority: str | None = None,
    ) -> str:
        fields: dict[str, str] = {}
        if title is not None and str(title).strip():
            fields["title"] = str(title).strip()
        if description is not None and str(description).strip():
            fields["description"] = str(description).strip()
        if priority is not None and str(priority).strip():
            fields["priority"] = str(priority).strip()
        if not fields:
            return _err(
                "At least one of title, description, or priority is required for update_fields",
                code="invalid_arguments",
            )
        try:
            self.access.get_ticket_for_actor(acting_user_id, ticket_id)
            payload = TicketUpdate(**fields)
            updated = self.tickets.update_ticket(acting_user_id, ticket_id, payload)
            return _ok(updated.model_dump(mode="json"))
        except TicketAccessError as exc:
            return _err(exc.message, code="forbidden" if exc.status_code == 403 else "not_found")
        except Exception as exc:
            return _err(str(exc), code="validation_error")


# Backward-compatible alias for imports
TicketMcpHandlers = AssistantMcpHandlers