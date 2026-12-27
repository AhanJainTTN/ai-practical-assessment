from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.tickets.models import Ticket
from app.tickets.repository import TicketRepository
from app.users.models import User
from app.users.repository import UserRepository


class TicketAccessError(Exception):
    def __init__(self, message: str, status_code: int = 403) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class TicketAccessService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.tickets = TicketRepository(db)
        self.users = UserRepository(db)

    def _user(self, acting_user_id: int) -> User:
        user = self.users.get_by_id(acting_user_id)
        if user is None:
            raise TicketAccessError("acting user does not exist", status_code=422)
        return user

    def can_view_ticket(self, acting_user_id: int, ticket: Ticket) -> bool:
        user = self._user(acting_user_id)
        if user.role == "agent":
            return True
        return ticket.created_by == acting_user_id

    def assert_can_view(self, acting_user_id: int, ticket: Ticket) -> None:
        if not self.can_view_ticket(acting_user_id, ticket):
            raise TicketAccessError(
                "You are not authorized to view this ticket.",
                status_code=403,
            )

    def assert_can_modify(self, acting_user_id: int, ticket: Ticket) -> None:
        self.assert_can_view(acting_user_id, ticket)
        user = self._user(acting_user_id)
        if user.role == "requester" and ticket.created_by != acting_user_id:
            raise TicketAccessError(
                "You are not authorized to modify this ticket.",
                status_code=403,
            )

    def search_tickets(self, acting_user_id: int, query: str, limit: int = 10) -> list[Ticket]:
        user = self._user(acting_user_id)
        return self.tickets.search_visible(
            query=query,
            acting_user_id=acting_user_id,
            is_agent=user.role == "agent",
            limit=limit,
        )

    def get_ticket_for_actor(self, acting_user_id: int, ticket_id: int) -> Ticket:
        ticket = self.tickets.get_by_id(ticket_id)
        if ticket is None:
            raise TicketAccessError("Ticket not found", status_code=404)
        self.assert_can_view(acting_user_id, ticket)
        return ticket


def http_exception_from_access(exc: TicketAccessError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)