import json
from typing import Any

from sqlalchemy.orm import Session

from app.comments.schemas import CommentCreate
from app.comments.service import CommentService
from app.tickets.access import TicketAccessError, TicketAccessService
from app.tickets.schemas import TicketCreate
from app.tickets.service import TicketService


class McpToolError(Exception):
    def __init__(self, message: str, code: str = "tool_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


def _ok(data: Any) -> str:
    return json.dumps({"ok": True, "data": data})


def _err(message: str, code: str = "error") -> str:
    return json.dumps({"ok": False, "error": message, "code": code})


class TicketMcpHandlers:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.access = TicketAccessService(db)
        self.tickets = TicketService(db)
        self.comments = CommentService(db)

    def get_ticket_details(self, acting_user_id: int, ticket_id: int) -> str:
        try:
            ticket = self.access.get_ticket_for_actor(acting_user_id, ticket_id)
            detail = self.tickets.get_ticket(ticket_id)
            return _ok(detail.model_dump(mode="json"))
        except TicketAccessError as exc:
            return _err(exc.message, code="forbidden" if exc.status_code == 403 else "not_found")

    def search_tickets(self, acting_user_id: int, query: str) -> str:
        try:
            rows = self.access.search_tickets(acting_user_id, query)
            data = [
                {
                    "id": ticket.id,
                    "title": ticket.title,
                    "status": ticket.status,
                    "priority": ticket.priority,
                }
                for ticket in rows
            ]
            return _ok(data)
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
            created = self.tickets.create_ticket(payload)
            return _ok(created.model_dump(mode="json"))
        except Exception as exc:
            return _err(str(exc), code="validation_error")

    def add_ticket_comment(self, acting_user_id: int, ticket_id: int, comment: str) -> str:
        try:
            ticket = self.access.get_ticket_for_actor(acting_user_id, ticket_id)
            self.access.assert_can_modify(acting_user_id, ticket)
            created = self.comments.create_comment(
                ticket_id,
                CommentCreate(message=comment, created_by=acting_user_id),
            )
            return _ok(created.model_dump(mode="json"))
        except TicketAccessError as exc:
            return _err(exc.message, code="forbidden" if exc.status_code == 403 else "not_found")

    def update_ticket_status(self, acting_user_id: int, ticket_id: int, status: str) -> str:
        try:
            ticket = self.access.get_ticket_for_actor(acting_user_id, ticket_id)
            self.access.assert_can_modify(acting_user_id, ticket)
            updated = self.tickets.transition_ticket(ticket_id, status)
            return _ok(updated.model_dump(mode="json"))
        except TicketAccessError as exc:
            return _err(exc.message, code="forbidden" if exc.status_code == 403 else "not_found")
        except Exception as exc:
            return _err(str(exc), code="transition_error")