# Support Ticket Backend

FastAPI application for the Support Ticket Management System.

Ticket endpoints require `actingUserId` (query) and enforce roles (`customer`, `staff`, `resolver`) via `TicketAccessService`. Assistant MCP tools use the same rules.

Run from this directory:

```bash
uv sync
uv run uvicorn main:app --reload
```
