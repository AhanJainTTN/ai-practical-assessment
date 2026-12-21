from datetime import datetime, timezone

from app.tickets.access import TicketAccessError, TicketAccessService
from app.tickets.models import Ticket


def test_customer_cannot_view_other_users_ticket(db_session, seed_users):
    alice = seed_users["customer"]
    staff = seed_users["staff"]
    other = Ticket(
        title="Private",
        description="secret",
        priority="Low",
        status="Open",
        created_by=staff.id,
        assigned_to=None,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db_session.add(other)
    db_session.commit()

    access = TicketAccessService(db_session)
    try:
        access.get_ticket_for_actor(alice.id, other.id)
        assert False, "expected access error"
    except TicketAccessError as exc:
        assert exc.status_code == 403


def test_staff_can_view_any_ticket(db_session, seed_users):
    staff = seed_users["staff"]
    customer = seed_users["customer"]
    ticket = Ticket(
        title="Mine",
        description="body",
        priority="Medium",
        status="Open",
        created_by=customer.id,
        assigned_to=None,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db_session.add(ticket)
    db_session.commit()

    access = TicketAccessService(db_session)
    row = access.get_ticket_for_actor(staff.id, ticket.id)
    assert row.id == ticket.id


def test_search_scoped_to_customer(db_session, seed_users):
    alice = seed_users["customer"]
    staff = seed_users["staff"]
    for idx, creator in enumerate((alice, staff), start=1):
        db_session.add(
            Ticket(
                title=f"Login problem {idx}",
                description="cannot login",
                priority="High",
                status="Open",
                created_by=creator.id,
                assigned_to=None,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            ),
        )
    db_session.commit()

    access = TicketAccessService(db_session)
    rows = access.search_tickets(alice.id, "login")
    assert len(rows) == 1
    assert rows[0].created_by == alice.id


def test_resolver_sees_only_assigned_tickets(db_session, seed_users):
    customer = seed_users["customer"]
    resolver = seed_users["resolver"]
    assigned = Ticket(
        title="Assigned to Dave",
        description="work",
        priority="Medium",
        status="Open",
        created_by=customer.id,
        assigned_to=resolver.id,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    unassigned = Ticket(
        title="Unassigned customer ticket",
        description="hidden",
        priority="Low",
        status="Open",
        created_by=customer.id,
        assigned_to=None,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db_session.add_all([assigned, unassigned])
    db_session.commit()

    access = TicketAccessService(db_session)
    visible = access.list_visible_tickets(resolver.id)
    assert len(visible) == 1
    assert visible[0].id == assigned.id

    try:
        access.get_ticket_for_actor(resolver.id, unassigned.id)
        assert False, "expected access error"
    except TicketAccessError as exc:
        assert exc.status_code == 403