import re
from typing import Any

PRIORITIES = frozenset({"Low", "Medium", "High"})


def is_affirmative(text: str) -> bool:
    normalized = text.strip().lower()
    return normalized in {"yes", "y", "confirm", "proceed", "ok", "okay", "create it", "go ahead"}


def is_negative(text: str) -> bool:
    normalized = text.strip().lower()
    return normalized in {"no", "n", "cancel", "stop", "don't", "do not"}


def parse_priority_from_text(text: str) -> str | None:
    lower = text.lower()
    if re.search(r"\bhigh\b", lower):
        return "High"
    if re.search(r"\blow\b", lower):
        return "Low"
    if re.search(r"\bmedium\b", lower):
        return "Medium"
    return None


def amend_create_pending(pending: dict[str, Any], message: str) -> dict[str, Any] | None:
    if pending.get("type") != "create_ticket":
        return None
    updated = dict(pending)
    changed = False

    lower = message.lower()
    if "priority" in lower or parse_priority_from_text(message):
        priority = parse_priority_from_text(message)
        if priority and priority in PRIORITIES and priority != updated.get("priority"):
            updated["priority"] = priority
            changed = True

    title_match = re.search(
        r'title\s+(?:should be|is|:)\s*["“]?([^"”\n]+)',
        message,
        re.I,
    )
    if title_match:
        updated["title"] = title_match.group(1).strip()
        changed = True

    desc_match = re.search(r"description\s+(?:should be|is|:)\s*(.+)", message, re.I)
    if desc_match:
        updated["description"] = desc_match.group(1).strip()
        changed = True

    return updated if changed else None


def confirmation_reply(pending: dict[str, Any]) -> str:
    ptype = pending.get("type")
    if ptype == "create_ticket":
        return (
            "Please confirm the ticket, adjust priority/title/description, "
            "or reply **yes** to confirm / **no** to cancel.\n\n"
            f"I will create a ticket:\n"
            f"- Title: {pending['title']}\n"
            f"- Description: {pending['description']}\n"
            f"- Priority: {pending['priority']}\n"
            "Reply **yes** to confirm or **no** to cancel."
        )
    if ptype == "ticket_action":
        action = pending.get("action")
        ticket_id = pending.get("ticket_id")
        if action == "add_comment":
            return (
                f"Add this comment to ticket #{ticket_id}?\n"
                f"\"{pending.get('comment', '')}\"\n"
                "Reply **yes** to confirm or **no** to cancel."
            )
        if action == "set_status":
            return (
                f"Change ticket #{ticket_id} status to **{pending.get('status')}**?\n"
                "Reply **yes** to confirm or **no** to cancel."
            )
        if action == "update_fields":
            lines = [f"Update ticket #{ticket_id}:"]
            if pending.get("title"):
                lines.append(f"- Title: {pending['title']}")
            if pending.get("description"):
                lines.append(f"- Description: {pending['description']}")
            if pending.get("priority"):
                lines.append(f"- Priority: {pending['priority']}")
            lines.append("Reply **yes** to confirm or **no** to cancel.")
            return "\n".join(lines)
    return "Reply **yes** to confirm or **no** to cancel."


def success_reply(pending: dict[str, Any], data: dict[str, Any]) -> str:
    ptype = pending.get("type")
    if ptype == "create_ticket":
        return f"Ticket #{data.get('id')} created successfully."
    if ptype == "ticket_action":
        action = pending.get("action")
        if action == "add_comment":
            return f"Comment added to ticket #{pending['ticket_id']}."
        if action == "set_status":
            return f"Ticket #{pending['ticket_id']} status updated to {pending.get('status')}."
        if action == "update_fields":
            return f"Ticket #{pending['ticket_id']} updated successfully."
    return "The operation completed successfully."


def mcp_call_for_pending(pending: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    ptype = pending.get("type")
    if ptype == "create_ticket":
        return (
            "create_ticket",
            {
                "title": pending["title"],
                "description": pending["description"],
                "priority": pending["priority"],
            },
        )
    if ptype == "ticket_action":
        args: dict[str, Any] = {
            "action": pending["action"],
            "ticket_id": pending["ticket_id"],
        }
        action = pending["action"]
        if action == "add_comment":
            args["comment"] = pending["comment"]
        elif action == "set_status":
            args["status"] = pending["status"]
        elif action == "update_fields":
            if pending.get("title"):
                args["title"] = pending["title"]
            if pending.get("description"):
                args["description"] = pending["description"]
            if pending.get("priority"):
                args["priority"] = pending["priority"]
        return ("ticket_action", args)
    raise ValueError("Unknown pending action type")