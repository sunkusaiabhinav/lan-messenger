from datetime import datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class ScheduledMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    scheduled_for: AwareDatetime

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Message cannot be blank")
        return normalized


class ScheduledMessageResponse(BaseModel):
    id: int
    conversation_id: int
    content: str
    scheduled_for: datetime
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ScheduledMessageListResponse(BaseModel):
    scheduled_messages: list[ScheduledMessageResponse]
