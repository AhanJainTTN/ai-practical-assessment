from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.assistant.schemas import ChatRequest, ChatResponse
from app.assistant.service import AssistantService
from app.core.database import get_db

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post("/chat", response_model=ChatResponse)
def assistant_chat(payload: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    return AssistantService(db).chat(payload)