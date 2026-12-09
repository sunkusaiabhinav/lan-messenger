from datetime import datetime

from pydantic import BaseModel


class NotificationResponse(BaseModel):
    id: int
    conversation_id: int | None
    notification_type: str
    summary: str
    created_at: datetime
    read_at: datetime | None


class NotificationListResponse(BaseModel):
    notifications: list[NotificationResponse]
    unread_count: int
