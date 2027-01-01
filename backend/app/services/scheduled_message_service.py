from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.conversation import ConversationMember
from app.models.message import Message
from app.models.scheduled_message import ScheduledMessage
from app.models.user import User
from app.services.notification_service import create_conversation_notifications


class ScheduledMessageNotFound(Exception):
    pass


class InvalidScheduleTime(Exception):
    pass


def create_scheduled_message(
    db: Session,
    conversation_id: int,
    sender: User,
    content: str,
    scheduled_for: datetime,
) -> ScheduledMessage:
    _require_membership(db, conversation_id, sender.id)
    now = datetime.now(timezone.utc)
    if scheduled_for <= now or scheduled_for > now + timedelta(days=365):
        raise InvalidScheduleTime

    scheduled_message = ScheduledMessage(
        conversation_id=conversation_id,
        sender_id=sender.id,
        content=content,
        scheduled_for=scheduled_for,
    )
    db.add(scheduled_message)
    db.commit()
    db.refresh(scheduled_message)
    return scheduled_message


def list_scheduled_messages(
    db: Session,
    conversation_id: int,
    user_id: int,
) -> list[ScheduledMessage]:
    _require_membership(db, conversation_id, user_id)
    return db.scalars(
        select(ScheduledMessage)
        .where(
            ScheduledMessage.conversation_id == conversation_id,
            ScheduledMessage.sender_id == user_id,
            ScheduledMessage.status == "scheduled",
        )
        .order_by(ScheduledMessage.scheduled_for, ScheduledMessage.id)
    ).all()


def cancel_scheduled_message(
    db: Session,
    conversation_id: int,
    scheduled_message_id: int,
    user_id: int,
) -> None:
    _require_membership(db, conversation_id, user_id)
    result = db.execute(
        update(ScheduledMessage)
        .where(
            ScheduledMessage.id == scheduled_message_id,
            ScheduledMessage.conversation_id == conversation_id,
            ScheduledMessage.sender_id == user_id,
            ScheduledMessage.status == "scheduled",
        )
        .values(status="cancelled")
    )
    if result.rowcount != 1:
        db.rollback()
        raise ScheduledMessageNotFound
    db.commit()


def deliver_due_scheduled_messages(
    db: Session,
    limit: int = 50,
) -> list[dict[str, object]]:
    now = datetime.now(timezone.utc)
    due_ids = db.scalars(
        select(ScheduledMessage.id)
        .where(
            ScheduledMessage.status == "scheduled",
            ScheduledMessage.scheduled_for <= now,
        )
        .order_by(ScheduledMessage.scheduled_for, ScheduledMessage.id)
        .limit(limit)
    ).all()
    delivered: list[dict[str, object]] = []

    for scheduled_id in due_ids:
        scheduled = db.scalar(
            select(ScheduledMessage)
            .where(ScheduledMessage.id == scheduled_id)
            .with_for_update(skip_locked=True)
        )
        if scheduled is None or scheduled.status != "scheduled":
            continue

        claimed = db.execute(
            update(ScheduledMessage)
            .where(
                ScheduledMessage.id == scheduled_id,
                ScheduledMessage.status == "scheduled",
                ScheduledMessage.scheduled_for <= now,
            )
            .values(status="sent", delivered_at=now)
            .execution_options(synchronize_session=False)
        )
        if claimed.rowcount != 1:
            db.rollback()
            continue

        membership = db.get(
            ConversationMember,
            (scheduled.conversation_id, scheduled.sender_id),
        )
        sender = db.get(User, scheduled.sender_id)
        if membership is None or sender is None or not sender.is_active:
            scheduled.status = "cancelled"
            scheduled.delivered_at = None
            db.commit()
            continue

        message = Message(
            conversation_id=scheduled.conversation_id,
            sender_id=scheduled.sender_id,
            content=scheduled.content,
        )
        db.add(message)
        db.flush()
        scheduled.sent_message_id = message.id
        create_conversation_notifications(
            db,
            scheduled.conversation_id,
            scheduled.sender_id,
            "message",
            f"{sender.username}: {scheduled.content}",
        )
        db.commit()
        db.refresh(message)

        delivered.append(
            {
                "conversation_id": message.conversation_id,
                "scheduled_message_id": scheduled.id,
                "message": {
                    "id": message.id,
                    "conversation_id": message.conversation_id,
                    "sender_id": message.sender_id,
                    "sender_username": sender.username,
                    "content": message.content,
                    "created_at": message.created_at.isoformat(),
                    "expires_at": None,
                    "is_deleted": False,
                    "undo_until": None,
                    "edited_at": None,
                    "reference": None,
                    "reactions": [],
                    "receipts": [],
                    "attachments": [],
                },
            }
        )

    return delivered


def _require_membership(
    db: Session,
    conversation_id: int,
    user_id: int,
) -> None:
    membership = db.get(ConversationMember, (conversation_id, user_id))
    if membership is None:
        raise ScheduledMessageNotFound
