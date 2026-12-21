"""Canonical ticket facts mirrored in RAG and assistant system prompts."""

from app.tickets.service import ALLOWED_TRANSITIONS, VALID_STATUSES

PRIORITIES: tuple[str, ...] = ("Low", "Medium", "High")

CANONICAL_FACTS_TEXT = f"""Application ticket facts (authoritative):
- Statuses: {", ".join(sorted(VALID_STATUSES))}.
- Allowed transitions: {", ".join(f"{k} -> {', '.join(sorted(v))}" for k, v in ALLOWED_TRANSITIONS.items() if v)}.
- Priorities: {", ".join(PRIORITIES)}.
- Live ticket data (IDs, status, comments) comes from application tools only, not from the knowledge base.
- staff may access all tickets; customer only tickets they created; resolver only tickets assigned to them (server-enforced).
"""