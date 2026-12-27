from datetime import datetime, timezone

from app.tickets.access import TicketAccessError, TicketAccessService
from app.tickets.models import Ticket


def test_requester_cannot_view_other_users_ticket(db_session, seed_users):
    alice = seed_users["requester"]
    agent = seed_users["agent"]
    other = Ticket(
        title="Private",
        description="secret",
        priority="Low",
        status="Open",
        created_by=agent.id,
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


def test_agent_can_view_any_ticket(db_session, seed_users):
    agent = seed_users["agent"]
    requester = seed_users["requester"]
    ticket = Ticket(
        title="Mine",
        description="body",
        priority="Medium",
        status="Open",
        created_by=requester.id,
        assigned_to=None,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db_session.add(ticket)
    db_session.commit()

    access = TicketAccessService(db_session)
    row = access.get_ticket_for_actor(agent.id, ticket.id)
    assert row.id == ticket.id


def test_search_scoped_to_requester(db_session, seed_users):
    alice = seed_users["requester"]
    bob = seed_users["agent"]
    for idx, creator in enumerate((alice, bob), start=1):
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