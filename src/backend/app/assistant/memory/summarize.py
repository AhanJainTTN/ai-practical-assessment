import logging
from typing import TYPE_CHECKING

from app.assistant.llm import GeminiClient, GeminiUnavailable
from app.assistant.memory.repository import ConversationRepository
from app.assistant.models import AssistantMessage
from app.core.config import settings

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_SUMMARY_SYSTEM = """You summarize support chat threads for context recovery.
Include: topics discussed, ticket IDs mentioned, open questions, staged confirmations.
Do not claim ticket changes succeeded unless explicitly confirmed in the messages.
Do not include secrets or credentials. Be concise."""


def _cap_summary(text: str) -> str:
    limit = settings.assistant_summary_max_chars
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _format_messages_for_summary(messages: list[AssistantMessage]) -> str:
    lines: list[str] = []
    for msg in messages:
        label = "User" if msg.role == "user" else "Assistant"
        lines.append(f"{label}: {msg.content}")
    return "\n".join(lines)


def maybe_summarize_conversation(
    db: "Session",
    *,
    conversation_id: int,
    gemini: GeminiClient,
) -> None:
    if not gemini.available:
        return

    repo = ConversationRepository(db)
    conv = repo.get_conversation(conversation_id)
    if conv is None:
        return

    rows = repo.list_messages(conversation_id)
    count = len(rows)
    threshold = settings.assistant_summarize_every_messages
    if count <= threshold:
        return

    last_count = conv.summary_message_count
    if last_count is not None and (count - last_count) < threshold:
        return

    recent = settings.assistant_max_recent_messages
    if count <= recent:
        return

    # Messages in the summarize window: older than the verbatim tail, and since last summarize.
    summarize_end = count - recent
    if last_count is None:
        start_index = 0
    else:
        start_index = min(last_count, summarize_end)

    chunk = rows[start_index:summarize_end]
    if not chunk and not conv.summary:
        return

    user_prompt_parts: list[str] = []
    if conv.summary:
        user_prompt_parts.append(f"Previous summary:\n{conv.summary}\n")
    if chunk:
        user_prompt_parts.append(
            "New messages to incorporate:\n" + _format_messages_for_summary(chunk),
        )
    user_prompt = "\n".join(user_prompt_parts).strip()
    if not user_prompt:
        return

    try:
        summary_text = gemini.summarize_conversation(
            user_prompt=user_prompt,
            system_instruction=_SUMMARY_SYSTEM,
        )
    except GeminiUnavailable:
        logger.warning("conversation summarize failed for conversation_id=%s", conversation_id)
        return

    if not summary_text:
        return

    capped = _cap_summary(summary_text)
    repo.set_summary(conversation_id, capped, message_count=count)


def build_history_with_summary(
    *,
    summary: str | None,
    history_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    history = list(history_rows)
    if summary and summary.strip():
        history = [
            {
                "role": "assistant",
                "content": f"Earlier in this conversation (summary): {summary.strip()}",
            },
            *history,
        ]
    return history