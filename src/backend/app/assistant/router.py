from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.assistant.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationDetail,
    ConversationListItem,
)
from app.assistant.service import AssistantService, mcp_from_request
from app.core.database import get_db

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.get("/conversations", response_model=list[ConversationListItem])
def list_assistant_conversations(
    acting_user_id: int = Query(..., alias="actingUserId"),
    db: Session = Depends(get_db),
) -> list[ConversationListItem]:
    return AssistantService(db).list_conversations(acting_user_id)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_assistant_conversation(
    conversation_id: int,
    acting_user_id: int = Query(..., alias="actingUserId"),
    db: Session = Depends(get_db),
) -> ConversationDetail:
    return AssistantService(db).get_conversation(acting_user_id, conversation_id)


@router.post("/chat", response_model=ChatResponse)
async def assistant_chat(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ChatResponse:
    mcp = mcp_from_request(request)
    return await AssistantService(db, mcp=mcp).chat(payload)