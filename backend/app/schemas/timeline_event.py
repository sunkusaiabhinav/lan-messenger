from datetime import datetime

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


class TimelineEventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    starts_at: AwareDatetime
    reminder_minutes: int | None = Field(default=None, ge=0, le=10080)

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Event title cannot be blank")
        return normalized

    @field_validator("description")
    @classmethod
    def empty_description_becomes_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class TimelineEventResponse(BaseModel):
    id: int
    conversation_id: int
    created_by_id: int
    created_by_username: str
    title: str
    description: str | None = None
    starts_at: datetime
    reminder_at: datetime | None = None
    reminder_sent_at: datetime | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TimelineEventListResponse(BaseModel):
    events: list[TimelineEventResponse]
