from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.assistant.models import AssistantConversation, AssistantMessage  # noqa: F401
from app.comments.models import Comment  # noqa: F401 — register SQLAlchemy mapper
from app.core.database import Base, get_db
from app.tickets.models import Ticket  # noqa: F401 — register SQLAlchemy mapper
from app.users.models import User  # noqa: F401 — register SQLAlchemy mapper
from main import create_app

TEST_DATABASE_URL = "sqlite://"


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db

    class _StubMcp:
        async def call_tool(self, tool_name: str, acting_user_id: int, arguments: dict):
            return {"ok": True, "data": {}}

    with TestClient(app) as test_client:
        test_client.app.state.mcp = _StubMcp()
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def seed_users(db_session: Session) -> dict[str, User]:
    customer = User(name="Alice", email="alice@example.com", role="customer")
    staff = User(name="Bob", email="bob@example.com", role="staff")
    resolver = User(name="Dave", email="dave@example.com", role="resolver")
    db_session.add_all([customer, staff, resolver])
    db_session.commit()
    db_session.refresh(customer)
    db_session.refresh(staff)
    db_session.refresh(resolver)
    return {"customer": customer, "staff": staff, "resolver": resolver}