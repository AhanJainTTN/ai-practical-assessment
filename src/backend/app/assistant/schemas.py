from pydantic import BaseModel, ConfigDict, Field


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