from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserSearchResult(BaseModel):
    id: int
    username: str

    model_config = ConfigDict(from_attributes=True)


class DirectConversationCreate(BaseModel):
    user_id: int = Field(gt=0)


class GroupConversationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    user_ids: list[int] = Field(min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Group name cannot be blank")
        return normalized


class GroupMemberInvite(BaseModel):
    user_id: int = Field(gt=0)


class GroupMemberResponse(BaseModel):
    id: int
    username: str
    joined_at: datetime
    is_admin: bool


class GroupMembersResponse(BaseModel):
    members: list[GroupMemberResponse]


class ConversationResponse(BaseModel):
    id: int
    conversation_type: str
    other_user: UserSearchResult | None = None
    created_at: datetime
    name: str | None = None
    member_count: int = 0
    unread_count: int = 0
    last_activity_at: datetime | None = None


class ConversationListResponse(BaseModel):
    conversations: list[ConversationResponse]
