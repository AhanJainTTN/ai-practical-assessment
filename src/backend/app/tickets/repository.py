from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload, selectinload

from app.comments.models import Comment
from app.tickets.models import Ticket


class TicketRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _apply_role_visibility(self, query, *, role: str, acting_user_id: int):
        if role == "staff":
            return query
        if role == "customer":
            return query.filter(Ticket.created_by == acting_user_id)
        if role == "resolver":
            return query.filter(Ticket.assigned_to == acting_user_id)
        return query.filter(False)

    def list_visible(
        self,
        *,
        role: str,
        acting_user_id: int,
        status: str | None = None,
    ) -> list[Ticket]:
        query = (
            self.db.query(Ticket)
            .options(
                joinedload(Ticket.creator),
                joinedload(Ticket.assignee),
            )
            .order_by(Ticket.created_at.desc())
        )
        query = self._apply_role_visibility(query, role=role, acting_user_id=acting_user_id)
        if status is not None:
            query = query.filter(Ticket.status == status)
        return query.all()

    def list_visible_with_comments(self, *, role: str, acting_user_id: int) -> list[Ticket]:
        query = (
            self.db.query(Ticket)
            .options(
                joinedload(Ticket.creator),
                joinedload(Ticket.assignee),
                selectinload(Ticket.comments).joinedload(Comment.creator),
            )
            .order_by(Ticket.created_at.desc())
        )
        query = self._apply_role_visibility(query, role=role, acting_user_id=acting_user_id)
        return query.all()

    def get_by_id(self, ticket_id: int) -> Ticket | None:
        return (
            self.db.query(Ticket)
            .options(
                joinedload(Ticket.creator),
                joinedload(Ticket.assignee),
                selectinload(Ticket.comments).joinedload(Comment.creator),
            )
            .filter(Ticket.id == ticket_id)
            .first()
        )

    def get_by_id_simple(self, ticket_id: int) -> Ticket | None:
        return (
            self.db.query(Ticket)
            .options(
                joinedload(Ticket.creator),
                joinedload(Ticket.assignee),
            )
            .filter(Ticket.id == ticket_id)
            .first()
        )

    def search_visible(
        self,
        *,
        query: str,
        role: str,
        acting_user_id: int,
        limit: int = 10,
    ) -> list[Ticket]:
        pattern = f"%{query.strip()}%"
        base = (
            self.db.query(Ticket)
            .options(joinedload(Ticket.creator), joinedload(Ticket.assignee))
            .filter(
                or_(
                    Ticket.title.ilike(pattern),
                    Ticket.description.ilike(pattern),
                )
            )
            .order_by(Ticket.updated_at.desc())
        )
        base = self._apply_role_visibility(base, role=role, acting_user_id=acting_user_id)
        return base.limit(limit).all()

    def list_by_creator(self, created_by: int) -> list[Ticket]:
        return (
            self.db.query(Ticket)
            .options(
                joinedload(Ticket.creator),
                joinedload(Ticket.assignee),
                selectinload(Ticket.comments),
            )
            .filter(Ticket.created_by == created_by)
            .order_by(Ticket.created_at.desc())
            .all()
        )

    def add(self, ticket: Ticket) -> Ticket:
        self.db.add(ticket)
        self.db.commit()
        self.db.refresh(ticket)
        return ticket

    def save(self, ticket: Ticket) -> Ticket:
        self.db.commit()
        self.db.refresh(ticket)
        return ticket
