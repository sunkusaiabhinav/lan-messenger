from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    reply_to_message_id: int | None = Field(default=None, gt=0)
    expires_in_seconds: int | None = Field(default=None, ge=1, le=604800)

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        normalized_value = value.strip()
        if not normalized_value:
            raise ValueError("Message cannot be blank")
        return normalized_value


class MessageEditRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        normalized_value = value.strip()
        if not normalized_value:
            raise ValueError("Message cannot be blank")
        return normalized_value


class MessageForwardRequest(BaseModel):
    target_conversation_id: int = Field(gt=0)


class MessageReactionRequest(BaseModel):
    emoji: str = Field(min_length=1, max_length=16)

    @field_validator("emoji")
    @classmethod
    def emoji_must_be_supported(cls, value: str) -> str:
        if value not in {"👍", "❤️", "😂", "😮", "😢", "🙏"}:
            raise ValueError("Unsupported reaction")
        return value


class MessageAttachmentResponse(BaseModel):
    id: int
    filename: str
    media_type: str
    size_bytes: int
    download_url: str


class MessageReferenceResponse(BaseModel):
    id: int
    sender_username: str
    content: str
    is_deleted: bool
    reference_type: str


class MessageReactionResponse(BaseModel):
    emoji: str
    count: int
    reacted_by_me: bool


class MessageReceiptResponse(BaseModel):
    user_id: int
    username: str
    status: str
    read_at: datetime | None = None


class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    sender_id: int
    sender_username: str
    content: str
    created_at: datetime
    expires_at: datetime | None = None
    is_deleted: bool = False
    undo_until: datetime | None = None
    edited_at: datetime | None = None
    reference: MessageReferenceResponse | None = None
    reactions: list[MessageReactionResponse] = Field(default_factory=list)
    receipts: list[MessageReceiptResponse] = Field(default_factory=list)
    attachments: list[MessageAttachmentResponse] = Field(
        default_factory=list
    )


class MessageListResponse(BaseModel):
    messages: list[MessageResponse]


class PinnedMessageResponse(BaseModel):
    id: int
    conversation_id: int
    sender_id: int
    sender_username: str
    content: str
    created_at: datetime
    pinned_by_id: int
    pinned_by_username: str
    pinned_at: datetime


class PinnedMessageListResponse(BaseModel):
    pinned_messages: list[PinnedMessageResponse]
    can_pin: bool
