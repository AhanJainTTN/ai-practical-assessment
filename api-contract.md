# API Contract

Base URL: `http://localhost:8000` (local dev). All JSON responses unless noted. Error shape follows FastAPI conventions.

## Shared error responses

| Status | When | Body |
|--------|------|------|
| 422 | Validation failure | `{ "detail": [ { "loc": [...], "msg": "...", "type": "..." } ] }` |
| 400 | Business rule failure (e.g. invalid transition) | `{ "detail": "..." }` |
| 403 | Acting user may not view or modify this ticket | `{ "detail": "..." }` |
| 404 | Resource not found | `{ "detail": "..." }` |

### Acting user and roles

Most ticket routes require **`actingUserId`** (query, integer): the seeded user the client is “acting as”. There is no session auth.

User **`role`** controls visibility and writes (same rules for REST and assistant MCP):

| Role | Sees |
|------|------|
| `customer` | Tickets where `createdBy` = acting user |
| `staff` | All tickets |
| `resolver` | Tickets where `assignedTo` = acting user |

`customer` may create tickets only for themselves (`createdBy` = `actingUserId`). `staff` may create for any user. `resolver` may not create tickets.

---

## GET /api/users

**Purpose:** List seeded users for Acting-as selector and assignee dropdown.

### Response

```json
[
  { "id": 1, "name": "...", "email": "...", "role": "customer" }
]
```

`role` is one of `customer`, `staff`, `resolver`.

---

## GET /api/tickets

**Purpose:** List tickets visible to the acting user; optional status filter. Default sort: `createdAt` descending.

### Query parameters

| Param | Type | Notes |
|-------|------|-------|
| `actingUserId` | integer | Required. |
| `status` | string | Optional. One of `Open`, `In Progress`, `Resolved`, `Closed`, `Cancelled`. Omit for all. |

### Response

```json
[
  {
    "id": 1,
    "title": "...",
    "description": "...",
    "priority": "Medium",
    "status": "Open",
    "assignedTo": { "id": 2, "name": "...", "email": "..." },
    "createdBy": { "id": 1, "name": "...", "email": "..." },
    "createdAt": "2026-01-01T00:00:00",
    "updatedAt": "2026-01-01T00:00:00"
  }
]
```

`assignedTo` may be `null`.

---

## POST /api/tickets

**Purpose:** Create a ticket. Status is always `Open` (server-set).

### Query parameters

| Param | Type | Notes |
|-------|------|-------|
| `actingUserId` | integer | Required. Subject to create permissions (see Acting user and roles). |

### Request

```json
{
  "title": "string",
  "description": "string",
  "priority": "Low | Medium | High",
  "createdBy": 1,
  "assignedTo": 2
}
```

`assignedTo` optional (omit or `null` for unassigned).

### Validation rules

- `title`, `description`: required, non-empty
- `priority`: required; must be `Low`, `Medium`, or `High`
- `createdBy`: required; must reference existing user
- `assignedTo`: optional; if provided, must reference existing user
- `status`: not accepted from client; always `Open`

### Response

`201` — created ticket object (same shape as list item).

---

## GET /api/tickets/{id}

**Purpose:** Ticket detail including comments.

### Query parameters

| Param | Type | Notes |
|-------|------|-------|
| `actingUserId` | integer | Required. |

### Response

```json
{
  "id": 1,
  "title": "...",
  "description": "...",
  "priority": "Medium",
  "status": "Open",
  "assignedTo": null,
  "createdBy": { "id": 1, "name": "...", "email": "..." },
  "createdAt": "...",
  "updatedAt": "...",
  "comments": [
    {
      "id": 1,
      "message": "...",
      "createdBy": { "id": 1, "name": "...", "email": "..." },
      "createdAt": "..."
    }
  ]
}
```

### Error responses

- `403` if acting user may not view the ticket
- `404` if ticket not found

---

## PATCH /api/tickets/{id}

**Purpose:** Update ticket fields (not status). Title, description, priority, assignee editable in any status.

### Query parameters

| Param | Type | Notes |
|-------|------|-------|
| `actingUserId` | integer | Required. |

### Request

Partial update — only include fields to change:

```json
{
  "title": "string",
  "description": "string",
  "priority": "High",
  "assignedTo": null
}
```

### Validation rules

- Same field rules as create for any field sent
- `assignedTo` may be `null` to unassign
- Status changes are **not** allowed on this endpoint

### Response

`200` — updated ticket object.

### Error responses

- `403` if acting user may not modify the ticket
- `404` if ticket not found
- `422` for invalid priority or non-existent assignee

---

## POST /api/tickets/{id}/transitions

**Purpose:** Change ticket status via state machine only.

### Query parameters

| Param | Type | Notes |
|-------|------|-------|
| `actingUserId` | integer | Required. |

### Request

```json
{
  "status": "In Progress"
}
```

### Allowed transitions

| From | To |
|------|-----|
| Open | In Progress, Cancelled |
| In Progress | Resolved, Cancelled |
| Resolved | Closed |

All other transitions → `400`.

### Response

`200` — updated ticket object with new status.

### Error responses

- `403` if acting user may not modify the ticket
- `404` if ticket not found
- `400` if transition is invalid

---

## POST /api/tickets/{id}/comments

**Purpose:** Add a comment to a ticket (any ticket status, including Closed/Cancelled).

### Query parameters

| Param | Type | Notes |
|-------|------|-------|
| `actingUserId` | integer | Required. Must match `createdBy` in the body. |

### Request

```json
{
  "message": "string",
  "createdBy": 1
}
```

### Validation rules

- `message`: required, non-empty
- `createdBy`: required; must reference existing user
- `ticketId` implied from path; ticket must exist

### Response

`201` — created comment object.

### Error responses

- `403` if acting user may not modify the ticket
- `404` if ticket not found
- `422` for empty message, invalid `createdBy`, or `createdBy` ≠ `actingUserId`

---

## GET /api/tickets/export.csv

**Purpose:** Export tickets visible to the acting user as CSV (same visibility as list).

### Query parameters

| Param | Type | Notes |
|-------|------|-------|
| `actingUserId` | integer | Required. |

### Response

`200` — `text/csv` attachment.

Columns (per [ui-flow.md](ui-flow.md)): `id`, `title`, `description`, `priority`, `status`, assignee name, assignee email, creator name, creator email, `createdAt`, `updatedAt`, `commentCount`, `comments` (messages joined with ` | `).

If no matching tickets: CSV with headers only (success, not an error).

### Error responses

- `422` if `actingUserId` missing or invalid user

---

## Assistant API

Conversation memory is stored in `assistant_conversations` / `assistant_messages` (not in the knowledge base or ticket tables). Long threads may be summarized server-side; the model receives a summary plus the most recent messages on each chat turn.

### GET /api/assistant/conversations

**Purpose:** List chat threads for the acting user (newest `updatedAt` first).

### Query parameters

| Param | Type | Notes |
|-------|------|-------|
| `actingUserId` | integer | Required. |

### Response

```json
[
  {
    "conversationId": 1,
    "updatedAt": "2026-01-01T12:00:00+00:00",
    "preview": "First user message…",
    "pendingConfirmation": false,
    "summarySnippet": null
  }
]
```

### Error responses

- `422` if `actingUserId` invalid

---

### GET /api/assistant/conversations/{id}

**Purpose:** Full message history for one thread (for UI hydration).

### Query parameters

| Param | Type | Notes |
|-------|------|-------|
| `actingUserId` | integer | Required. |

### Response

```json
{
  "conversationId": 1,
  "summary": "Optional server summary of older turns",
  "pendingConfirmation": false,
  "messages": [
    {
      "role": "user",
      "content": "…",
      "createdAt": "…",
      "sources": []
    }
  ]
}
```

Assistant messages may include `sources` (KB refs) in `sources`.

### Error responses

- `403` if conversation belongs to another user
- `404` if conversation not found
- `422` if `actingUserId` invalid

---

### POST /api/assistant/chat

**Purpose:** Send a user message; creates a conversation when `conversationId` is omitted.

### Request

```json
{
  "message": "string",
  "actingUserId": 1,
  "conversationId": null
}
```

### Response

```json
{
  "conversationId": 1,
  "reply": "…",
  "sources": [],
  "pendingConfirmation": false
}
```

### Error responses

- `403` if `conversationId` belongs to another user
- `404` if `conversationId` not found
- `503` if assistant or MCP unavailable
