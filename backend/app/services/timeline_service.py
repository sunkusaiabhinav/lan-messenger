from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.conversation import ConversationMember
from app.models.notification import Notification
from app.models.timeline_event import TimelineEvent
from app.models.user import User


class TimelineEventNotFound(Exception):
    pass


class InvalidEventTime(Exception):
    pass


def create_timeline_event(
    db: Session,
    conversation_id: int,
    creator: User,
    title: str,
    description: str | None,
    starts_at: datetime,
    reminder_minutes: int | None,
) -> TimelineEvent:
    _require_membership(db, conversation_id, creator.id)
    now = datetime.now(timezone.utc)
    if starts_at <= now or starts_at > now + timedelta(days=365):
        raise InvalidEventTime

    reminder_at = (
        starts_at - timedelta(minutes=reminder_minutes)
        if reminder_minutes is not None
        else None
    )
    event = TimelineEvent(
        conversation_id=conversation_id,
        created_by_id=creator.id,
        title=title,
        description=description,
        starts_at=starts_at,
        reminder_at=reminder_at,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def list_timeline_events(
    db: Session,
    conversation_id: int,
    user_id: int,
) -> list[tuple[TimelineEvent, str]]:
    _require_membership(db, conversation_id, user_id)
    rows = db.execute(
        select(TimelineEvent, User.username)
        .join(User, User.id == TimelineEvent.created_by_id)
        .where(TimelineEvent.conversation_id == conversation_id)
        .order_by(TimelineEvent.starts_at, TimelineEvent.id)
        .limit(100)
    ).all()
    return [(row[0], row[1]) for row in rows]


def delete_timeline_event(
    db: Session,
    conversation_id: int,
    event_id: int,
    user_id: int,
) -> None:
    _require_membership(db, conversation_id, user_id)
    event = db.scalar(
        select(TimelineEvent).where(
            TimelineEvent.id == event_id,
            TimelineEvent.conversation_id == conversation_id,
        )
    )
    if event is None:
        raise TimelineEventNotFound
    if event.created_by_id != user_id:
        raise TimelineEventNotFound
    db.delete(event)
    db.commit()


def send_due_timeline_reminders(
    db: Session,
    limit: int = 50,
) -> int:
    now = datetime.now(timezone.utc)
    due_ids = db.scalars(
        select(TimelineEvent.id)
        .where(
            TimelineEvent.reminder_at.is_not(None),
            TimelineEvent.reminder_at <= now,
            TimelineEvent.reminder_sent_at.is_(None),
        )
        .order_by(TimelineEvent.reminder_at, TimelineEvent.id)
        .limit(limit)
    ).all()
    sent_count = 0

    for event_id in due_ids:
        event = db.scalar(
            select(TimelineEvent)
            .where(TimelineEvent.id == event_id)
            .with_for_update(skip_locked=True)
        )
        if (
            event is None
            or event.reminder_at is None
            or event.reminder_sent_at is not None
        ):
            continue

        claimed = db.execute(
            update(TimelineEvent)
            .where(
                TimelineEvent.id == event_id,
                TimelineEvent.reminder_sent_at.is_(None),
                TimelineEvent.reminder_at <= now,
            )
            .values(reminder_sent_at=now)
            .execution_options(synchronize_session=False)
        )
        if claimed.rowcount != 1:
            db.rollback()
            continue

        member_ids = db.scalars(
            select(ConversationMember.user_id)
            .join(User, User.id == ConversationMember.user_id)
            .where(
                ConversationMember.conversation_id == event.conversation_id,
                User.is_active.is_(True),
            )
        ).all()
        db.add_all(
            [
                Notification(
                    user_id=member_id,
                    conversation_id=event.conversation_id,
                    actor_id=event.created_by_id,
                    notification_type="timeline_reminder",
                    summary=f"Reminder: {event.title}"[:255],
                )
                for member_id in member_ids
            ]
        )
        db.commit()
        sent_count += 1

    return sent_count


def _require_membership(
    db: Session,
    conversation_id: int,
    user_id: int,
) -> None:
    membership = db.get(ConversationMember, (conversation_id, user_id))
    if membership is None:
        raise TimelineEventNotFound
