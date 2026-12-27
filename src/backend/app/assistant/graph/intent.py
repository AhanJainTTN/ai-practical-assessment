import re


TICKET_ID_RE = re.compile(r"(?:#|ticket\s*)(\d+)", re.IGNORECASE)


def extract_ticket_id(text: str) -> int | None:
    match = TICKET_ID_RE.search(text)
    if match:
        return int(match.group(1))
    return None


def is_affirmative(text: str) -> bool:
    normalized = text.strip().lower()
    return normalized in {"yes", "y", "confirm", "proceed", "ok", "okay", "create it", "go ahead"}


def is_negative(text: str) -> bool:
    normalized = text.strip().lower()
    return normalized in {"no", "n", "cancel", "stop", "don't", "do not"}


def is_policy_question(text: str) -> bool:
    lower = text.lower()
    keywords = [
        "sla",
        "policy",
        "priority",
        "how do i",
        "what is your",
        "resolution",
        "guideline",
        "faq",
    ]
    return any(word in lower for word in keywords)


def is_create_intent(text: str) -> bool:
    lower = text.lower()
    return "create" in lower and "ticket" in lower


def is_comment_intent(text: str) -> bool:
    lower = text.lower()
    return "comment" in lower and "ticket" in lower


def is_status_change_intent(text: str) -> bool:
    lower = text.lower()
    return any(word in lower for word in ("cancel", "close")) and "ticket" in lower


def is_ticket_lookup(text: str) -> bool:
    if is_comment_intent(text) or is_create_intent(text) or is_status_change_intent(text):
        return False
    lower = text.lower()
    if extract_ticket_id(text):
        return True
    return "status of ticket" in lower or "ticket details" in lower or "show me ticket" in lower


def extract_comment_body(text: str) -> str:
    if ":" in text:
        body = text.split(":", 1)[1].strip()
        if body:
            return body
    lowered = text.lower()
    for marker in ("add a comment", "add comment", "comment on ticket", "comment to ticket"):
        idx = lowered.find(marker)
        if idx != -1:
            rest = text[idx + len(marker) :].strip()
            if rest.lower().startswith("to ticket"):
                rest = rest[11:].strip()
            ticket_match = TICKET_ID_RE.search(rest)
            if ticket_match:
                after_id = rest[ticket_match.end() :].strip().lstrip(":;-").strip()
                if after_id:
                    return after_id
    return text.strip()


def is_follow_up_update(text: str) -> bool:
    lower = text.lower()
    return "update" in lower or "yesterday" in lower or "refund" in lower or "previous ticket" in lower


def is_ticket_attribute_question(text: str) -> bool:
    lower = text.lower()
    phrases = (
        "who created",
        "who is the creator",
        "created by",
        "who made",
        "who is assigned",
        "assignee",
        "who owns",
    )
    return any(phrase in lower for phrase in phrases)


CREATE_TICKET_PREFIXES = (
    "create a new ticket:",
    "create new ticket:",
    "create a ticket:",
    "create ticket:",
)


def parse_priority_from_text(text: str) -> str | None:
    lower = text.lower()
    if re.search(r"\bhigh\b", lower):
        return "High"
    if re.search(r"\blow\b", lower):
        return "Low"
    if re.search(r"\bmedium\b", lower):
        return "Medium"
    return None


def extract_create_ticket_body(message: str) -> tuple[str | None, str | None]:
    lower = message.lower()
    for prefix in CREATE_TICKET_PREFIXES:
        if prefix in lower:
            start = lower.index(prefix)
            body = message[start + len(prefix) :].strip()
            if body:
                title = body.split("\n", 1)[0].strip()[:200]
                return title, body
    if "create" in lower and "ticket" in lower and ":" in message:
        body = message.split(":", 1)[1].strip()
        if body:
            title = body.split("\n", 1)[0].strip()[:200]
            return title, body
    return None, None


def amend_create_pending(pending: dict, message: str) -> dict | None:
    if pending.get("type") != "create_ticket":
        return None
    updated = dict(pending)
    changed = False

    lower = message.lower()
    if "priority" in lower or parse_priority_from_text(message):
        priority = parse_priority_from_text(message)
        if priority and priority != updated.get("priority"):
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