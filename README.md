# Support Ticket Management System

## Overview

A small internal application for managing support tickets. Users create, update, comment on, search, and progress tickets through a defined lifecycle.

**Scope:** Core requirements only. Stretch/optional features are out of scope.

## Tech Stack

| Layer | Choice | Rationale |
|-------|--------|-----------|
| Backend | FastAPI | Lean Python API; less bloat than Django for Core CRUD + validation |
| Frontend | Vite + React (JavaScript) | Familiar SPA for three screens; no Next.js/SSR overhead |
| Database | SQLite | Brief allows any RDBMS; simplest local setup and persistence |
| Data access | SQLAlchemy + Alembic | Schema migrations and seed scripts for FastAPI |
| Python tooling | uv | Fast, reproducible dependency management (`uv.lock`) |
| Tests | pytest + FastAPI TestClient | Mandatory state-machine integration tests against the API |
| UI styling | Lightweight CSS (variables/classes) | Linear-inspired look without component-library overhead |

**Acting-as user:** persisted in browser `localStorage` (client-only; no login). Required for ticket list/detail, writes, CSV export, and the assistant. Passed to the API as `actingUserId`.

**Roles** (seeded on each user; enforced on API and assistant):

| Role | Ticket visibility |
|------|-------------------|
| `customer` | Tickets they created |
| `staff` | All tickets |
| `resolver` | Tickets assigned to them |

Re-run [seed](database/seed-data/seed.py) after pulling role changes. Re-ingest the KB if role docs changed.

Stretch remains out of scope (no Docker, full auth, OpenAPI, user CRUD).

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (Python package manager)
- Node.js 18+ and npm (frontend)

## Project layout

- **Backend:** `src/backend/` — FastAPI app (feature/hybrid layout: `api/`, `core/`, `users/`, `tickets/`, `comments/`)
- **Frontend:** `src/frontend/` — Vite + React SPA
- **Database:** `database/schema-or-migrations/` (Alembic), `database/seed-data/` — see [database/setup-notes.md](database/setup-notes.md)

## Environment

Copy example env files and adjust if needed:

```bash
cp src/backend/.env.example src/backend/.env
cp src/frontend/.env.example src/frontend/.env
```

| Variable | Example | Used by |
|----------|---------|---------|
| `DATABASE_URL` | `sqlite:///./tickets.db` | Backend (relative to `src/backend/` when running uvicorn) |
| `CORS_ORIGINS` | `http://localhost:5173` | Backend |
| `VITE_API_URL` | `http://localhost:8000` | Frontend |

## Backend setup

```bash
cd src/backend
uv sync
```

### Database migrate and seed

Run from `src/backend` (creates `tickets.db` in this directory):

```bash
uv run alembic -c ../../database/schema-or-migrations/alembic.ini upgrade head
uv run python ../../database/seed-data/seed.py
```

The seed script wipes all app data (assistant chats, comments, tickets, users) and reseeds demo users, tickets, and comments. Re-run anytime for a predictable demo dataset. Chroma KB (`data/.chroma/`) is unchanged—re-run ingest if you need to refresh vectors.

### Start API

```bash
uv run uvicorn main:app --reload
```

API base: `http://localhost:8000` — routes under `/api/*` (see [api-contract.md](api-contract.md)).

## Frontend setup

```bash
cd src/frontend
npm install
npm run dev
```

App: `http://localhost:5173` — ticket list, create form, and detail screens.

## Database migrations

Alembic lives in `database/schema-or-migrations/`. Common commands from `src/backend`:

```bash
uv run alembic -c ../../database/schema-or-migrations/alembic.ini current
uv run alembic -c ../../database/schema-or-migrations/alembic.ini upgrade head
```

See [database/setup-notes.md](database/setup-notes.md) for full database workflow.

## Running tests

From `src/backend`:

```bash
cd src/backend
uv run pytest
```

Integration tests cover the ticket API (including role visibility), assistant authorization, and workflow behaviour. See [test-strategy.md](test-strategy.md) and [test-results.md](test-results.md).

## AI support assistant (C2)

Requires `GEMINI_API_KEY` in `src/backend/.env`. The API returns **503** if the key is missing or MCP is unavailable (tests use stubs and do not need a key).

**Conversation memory:** Chats are stored per acting user in SQLite. The assistant panel lists past threads and loads full history from the API. Long threads are summarized periodically (older turns compressed into `summary`; recent messages still sent verbatim to the model). This is separate from the RAG knowledge base and live ticket data.

Apply migration after pull:

```bash
uv run alembic -c ../../database/schema-or-migrations/alembic.ini upgrade head
```

### Knowledge base ingest

One-time (and after KB edits), from `src/backend`:

```bash
uv run python -m app.assistant.scripts.ingest_kb
```

Markdown sources live under `data/support_assistant_rag_knowledge_base/`. Vector data is stored in `data/.chroma/` (gitignored).

### Run stack locally

Terminal 1 — API:

```bash
cd src/backend
uv run alembic -c ../../database/schema-or-migrations/alembic.ini upgrade head
uv run uvicorn main:app --reload
```

The API starts a **stdio MCP server subprocess** on startup (ticket tools + knowledge search). To run the MCP server alone for debugging:

```bash
cd src/backend
uv run python -m app.assistant.mcp.server
```

Terminal 2 — frontend:

```bash
cd src/frontend
npm run dev
```

Select **Acting as** in the header, then use the **?** button (bottom-right) to open the assistant chat.
