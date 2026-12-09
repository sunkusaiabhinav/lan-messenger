from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserSearchResult(BaseModel):
    id: int
    username: str

    model_config = ConfigDict(from_attributes=True)


class DirectConversationCreate(BaseModel):
    user_id: int = Field(gt=0)


class ConversationResponse(BaseModel):
    id: int
    conversation_type: str
    other_user: UserSearchResult
    created_at: datetime


class ConversationListResponse(BaseModel):
    conversations: list[ConversationResponse]
