# Application Canonical Facts (Support Ticket System)

This document matches the live application database and APIs. Static policy details may appear in other knowledge-base articles; **current ticket data is never in the knowledge base**—use authorized tools only.

## Ticket statuses

Allowed values: `Open`, `In Progress`, `Resolved`, `Closed`, `Cancelled`.

New tickets always start as **Open**.

## Allowed status transitions

| From | To |
|------|-----|
| Open | In Progress |
| Open | Cancelled |
| In Progress | Resolved |
| In Progress | Cancelled |
| Resolved | Closed |

All other transitions are invalid. There is no **Reopened** status. If the same issue returns after closure, create a new ticket or add a comment on the existing ticket if it is still open.

## Priority

Allowed values: **Low**, **Medium**, **High** (required on create).

## Users and roles

Seeded users only. Roles:

- **customer** — creates tickets and views own tickets (enforced server-side).
- **staff** — may view and work on all tickets in the system.
- **resolver** — may view and work only on tickets assigned to them.

## Fields

Ticket: title, description, priority, status, assignee (optional), creator, timestamps.

Comment: message, creator, timestamp. One comment type only (no internal notes). Comments are allowed in any ticket status.

## Live data

Ticket IDs, current status, comments, and assignments come from the application database via MCP tools, not from RAG retrieval.