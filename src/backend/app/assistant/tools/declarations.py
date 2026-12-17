"""Gemini function declarations (no acting_user_id)."""

from google.genai import types

TICKET_STATUS_ENUM = ["Open", "In Progress", "Resolved", "Closed", "Cancelled"]
PRIORITY_ENUM = ["Low", "Medium", "High"]
TOOL_NAMES = frozenset(
    {
        "search_knowledge_base",
        "find_tickets",
        "create_ticket",
        "ticket_action",
    },
)
WRITE_TOOL_NAMES = frozenset({"create_ticket", "ticket_action"})
KB_TOOL_NAMES = frozenset({"search_knowledge_base"})
TICKET_READ_TOOL_NAMES = frozenset({"find_tickets"})


def gemini_tool_declarations() -> list[types.Tool]:
    return [
        types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name="search_knowledge_base",
                    description="Search policy and how-to documentation in the knowledge base.",
                    parameters_json_schema={
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "Search query for documentation.",
                            },
                        },
                        "required": ["query"],
                    },
                ),
                types.FunctionDeclaration(
                    name="find_tickets",
                    description=(
                        "Look up live tickets the acting user can access. "
                        "Use ticket_id when known; otherwise use query text to search."
                    ),
                    parameters_json_schema={
                        "type": "object",
                        "properties": {
                            "ticket_id": {
                                "type": "integer",
                                "description": "Ticket id when the user gave a number.",
                            },
                            "query": {
                                "type": "string",
                                "description": "Search text when ticket id is unknown.",
                            },
                        },
                    },
                ),
                types.FunctionDeclaration(
                    name="create_ticket",
                    description=(
                        "Stage creating a new support ticket. The user must confirm before it is created."
                    ),
                    parameters_json_schema={
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "description": {"type": "string"},
                            "priority": {"type": "string", "enum": PRIORITY_ENUM},
                        },
                        "required": ["title", "description", "priority"],
                    },
                ),
                types.FunctionDeclaration(
                    name="ticket_action",
                    description=(
                        "Stage a change on an existing ticket (comment, status, or field update). "
                        "The user must confirm before it runs. "
                        "Use set_status for workflow status only; use update_fields for title, "
                        "description, or priority. Do not use update_fields for status or assignee."
                    ),
                    parameters_json_schema={
                        "type": "object",
                        "properties": {
                            "action": {
                                "type": "string",
                                "enum": ["add_comment", "set_status", "update_fields"],
                            },
                            "ticket_id": {"type": "integer"},
                            "comment": {"type": "string"},
                            "status": {"type": "string", "enum": TICKET_STATUS_ENUM},
                            "title": {"type": "string"},
                            "description": {"type": "string"},
                            "priority": {"type": "string", "enum": PRIORITY_ENUM},
                        },
                        "required": ["action", "ticket_id"],
                    },
                ),
            ],
        ),
    ]