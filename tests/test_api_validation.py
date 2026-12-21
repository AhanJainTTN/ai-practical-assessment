from helpers import create_open_ticket, ticket_in_status


def test_create_ticket_missing_required_fields_returns_422(client, seed_users):
    response = client.post(
        "/api/tickets",
        json={"title": "", "description": "desc", "priority": "Medium", "createdBy": seed_users["customer"].id},
        params={"actingUserId": seed_users["customer"].id},
    )

    assert response.status_code == 422


def test_create_ticket_invalid_priority_returns_422(client, seed_users):
    response = client.post(
        "/api/tickets",
        json={
            "title": "Title",
            "description": "Description",
            "priority": "Urgent",
            "createdBy": seed_users["customer"].id,
        },
        params={"actingUserId": seed_users["customer"].id},
    )

    assert response.status_code == 422


def test_assign_to_nonexistent_user_returns_422(client, seed_users):
    response = client.post(
        "/api/tickets",
        json={
            "title": "Title",
            "description": "Description",
            "priority": "Medium",
            "createdBy": seed_users["customer"].id,
            "assignedTo": 9999,
        },
        params={"actingUserId": seed_users["customer"].id},
    )

    assert response.status_code == 422
    assert "assignedTo user does not exist" in response.json()["detail"]


def test_comment_on_missing_ticket_returns_404(client, seed_users):
    response = client.post(
        "/api/tickets/9999/comments",
        json={"message": "Hello", "createdBy": seed_users["customer"].id},
        params={"actingUserId": seed_users["customer"].id},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Ticket not found"


def test_list_filter_by_status_returns_subset(client, seed_users):
    customer = seed_users["customer"]
    acting = customer.id
    ticket_in_status(client, acting, customer.id, "Open")
    ticket_in_status(client, acting, customer.id, "Resolved")

    response = client.get(
        "/api/tickets",
        params={"actingUserId": acting, "status": "Open"},
    )

    assert response.status_code == 200
    tickets = response.json()
    assert len(tickets) == 1
    assert tickets[0]["status"] == "Open"


def test_csv_export_with_no_matches_returns_headers_only(client, seed_users):
    create_open_ticket(client, seed_users["staff"].id, created_by=seed_users["staff"].id)

    response = client.get(
        "/api/tickets/export.csv",
        params={"actingUserId": seed_users["customer"].id},
    )

    assert response.status_code == 200
    lines = response.text.strip().splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("id,title,description,priority,status,")


def test_customer_cannot_list_staff_ticket_via_api(client, seed_users):
    staff = seed_users["staff"]
    customer = seed_users["customer"]
    created = create_open_ticket(client, staff.id, created_by=staff.id)

    response = client.get(
        f"/api/tickets/{created['id']}",
        params={"actingUserId": customer.id},
    )
    assert response.status_code == 403