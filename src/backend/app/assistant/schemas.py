from pydantic import BaseModel, ConfigDict, Field

from app.core.types import UtcDateTime


class ChatRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    message: str
    acting_user_id: int = Field(alias="actingUserId")
    conversation_id: int | None = Field(default=None, alias="conversationId")


class SourceRef(BaseModel):
    source_file: str = Field(serialization_alias="sourceFile")
    heading: str

    model_config = ConfigDict(populate_by_name=True)


class ChatResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    conversation_id: int = Field(serialization_alias="conversationId")
    reply: str
    sources: list[SourceRef] = Field(default_factory=list)
    pending_confirmation: bool = Field(serialization_alias="pendingConfirmation")


class ConversationListItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    conversation_id: int = Field(serialization_alias="conversationId")
    updated_at: UtcDateTime = Field(serialization_alias="updatedAt")
    preview: str
    pending_confirmation: bool = Field(serialization_alias="pendingConfirmation")
    summary_snippet: str | None = Field(default=None, serialization_alias="summarySnippet")


class ConversationMessageOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    role: str
    content: str
    created_at: UtcDateTime = Field(serialization_alias="createdAt")
    sources: list[SourceRef] = Field(default_factory=list)


class ConversationDetail(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    conversation_id: int = Field(serialization_alias="conversationId")
    summary: str | None = None
    pending_confirmation: bool = Field(serialization_alias="pendingConfirmation")
    messages: list[ConversationMessageOut] = Field(default_factory=list)