import logging
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.conversation import ConversationMember
from app.models.notification import Notification


logger = logging.getLogger(__name__)


class NotificationNotFound(Exception):
    pass


def create_conversation_notifications(
    db: Session,
    conversation_id: int,
    actor_id: int,
    notification_type: str,
    summary: str,
) -> None:
    recipient_ids = db.scalars(
        select(ConversationMember.user_id).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.user_id != actor_id,
        )
    ).all()
    db.add_all(
        [
            Notification(
                user_id=recipient_id,
                conversation_id=conversation_id,
                actor_id=actor_id,
                notification_type=notification_type,
                summary=summary[:255],
            )
            for recipient_id in recipient_ids
        ]
    )


def list_user_notifications(
    db: Session,
    user_id: int,
    limit: int,
) -> tuple[list[Notification], int]:
    notifications = db.scalars(
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
    ).all()
    unread_count = db.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.read_at.is_(None),
        )
    )
    return notifications, unread_count or 0


def mark_notification_read(
    db: Session,
    notification_id: int,
    user_id: int,
) -> Notification:
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
    )
    if notification is None:
        raise NotificationNotFound
    if notification.read_at is None:
        notification.read_at = datetime.now(timezone.utc)
        try:
            db.commit()
            db.refresh(notification)
        except SQLAlchemyError:
            db.rollback()
            logger.exception(
                "Database error while marking notification read. "
                "Notification ID: %s, user ID: %s",
                notification_id,
                user_id,
            )
            raise
    return notification


def mark_conversation_notifications_read(
    db: Session,
    conversation_id: int,
    user_id: int,
) -> int:
    notifications = db.scalars(
        select(Notification).where(
            Notification.conversation_id == conversation_id,
            Notification.user_id == user_id,
            Notification.read_at.is_(None),
        )
    ).all()
    if not notifications:
        return 0

    read_at = datetime.now(timezone.utc)
    for notification in notifications:
        notification.read_at = read_at
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while marking conversation notifications read. "
            "Conversation ID: %s, user ID: %s",
            conversation_id,
            user_id,
        )
        raise
    return len(notifications)


def mark_all_notifications_read(db: Session, user_id: int) -> int:
    notifications = db.scalars(
        select(Notification).where(
            Notification.user_id == user_id,
            Notification.read_at.is_(None),
        )
    ).all()
    if not notifications:
        return 0

    read_at = datetime.now(timezone.utc)
    for notification in notifications:
        notification.read_at = read_at
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while marking all notifications read. "
            "User ID: %s",
            user_id,
        )
        raise
    return len(notifications)
