from fastapi.testclient import TestClient


def create_open_ticket(
    client: TestClient,
    acting_user_id: int,
    created_by: int | None = None,
    **overrides,
) -> dict:
    creator = created_by if created_by is not None else acting_user_id
    payload = {
        "title": "Test ticket",
        "description": "Test description",
        "priority": "Medium",
        "createdBy": creator,
        **overrides,
    }
    response = client.post(
        "/api/tickets",
        json=payload,
        params={"actingUserId": acting_user_id},
    )
    assert response.status_code == 201
    return response.json()


def transition_ticket(
    client: TestClient,
    ticket_id: int,
    status: str,
    acting_user_id: int,
):
    return client.post(
        f"/api/tickets/{ticket_id}/transitions",
        json={"status": status},
        params={"actingUserId": acting_user_id},
    )


def ticket_in_status(
    client: TestClient,
    acting_user_id: int,
    created_by: int,
    status: str,
) -> dict:
    ticket = create_open_ticket(client, acting_user_id, created_by=created_by)
    paths: dict[str, list[str]] = {
        "Open": [],
        "In Progress": ["In Progress"],
        "Resolved": ["In Progress", "Resolved"],
        "Closed": ["In Progress", "Resolved", "Closed"],
        "Cancelled": ["Cancelled"],
    }
    for next_status in paths[status]:
        response = transition_ticket(client, ticket["id"], next_status, acting_user_id)
        assert response.status_code == 200, response.text
        ticket = response.json()
    return ticket