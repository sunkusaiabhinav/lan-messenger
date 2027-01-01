import asyncio
import unittest
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.conversation import Conversation, ConversationMember
from app.models.message import Message
from app.models.notification import Notification
from app.models.scheduled_message import ScheduledMessage
from app.models.timeline_event import TimelineEvent
from app.models.user import User
from app.routers.messages import list_messages
from app.services.message_service import get_conversation_messages
from app.services.scheduled_message_service import (
    ScheduledMessageNotFound,
    cancel_scheduled_message,
    create_scheduled_message,
    deliver_due_scheduled_messages,
)
from app.services.timeline_service import (
    create_timeline_event,
    send_due_timeline_reminders,
)


class ChatProductivityTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        self.db = self.session_factory()
        self.sender = User(
            username="sender",
            email="sender@example.com",
            hashed_password="unused-in-this-test",
        )
        self.recipient = User(
            username="recipient",
            email="recipient@example.com",
            hashed_password="unused-in-this-test",
        )
        self.conversation = Conversation(conversation_type="direct")
        self.db.add_all([self.sender, self.recipient, self.conversation])
        self.db.flush()
        self.db.add_all(
            [
                ConversationMember(
                    conversation_id=self.conversation.id,
                    user_id=self.sender.id,
                ),
                ConversationMember(
                    conversation_id=self.conversation.id,
                    user_id=self.recipient.id,
                ),
            ]
        )
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_scheduled_message_delivers_once_and_notifies_recipient(self):
        scheduled = create_scheduled_message(
            self.db,
            self.conversation.id,
            self.sender,
            "Follow up tomorrow",
            datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        scheduled.scheduled_for = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.db.commit()

        deliveries = deliver_due_scheduled_messages(self.db)
        self.db.refresh(scheduled)

        self.assertEqual(len(deliveries), 1)
        self.assertEqual(scheduled.status, "sent")
        self.assertEqual(
            deliveries[0]["message"]["content"],
            "Follow up tomorrow",
        )
        self.assertEqual(
            self.db.scalar(select(Message).where(Message.conversation_id == self.conversation.id)).content,
            "Follow up tomorrow",
        )
        self.assertEqual(
            self.db.scalar(
                select(Notification).where(
                    Notification.user_id == self.recipient.id,
                    Notification.notification_type == "message",
                )
            ).summary,
            "sender: Follow up tomorrow",
        )
        self.assertEqual(deliver_due_scheduled_messages(self.db), [])

    def test_scheduled_message_can_be_cancelled_only_while_pending(self):
        scheduled = create_scheduled_message(
            self.db,
            self.conversation.id,
            self.sender,
            "Cancel me",
            datetime.now(timezone.utc) + timedelta(minutes=5),
        )

        cancel_scheduled_message(
            self.db,
            self.conversation.id,
            scheduled.id,
            self.sender.id,
        )
        self.db.refresh(scheduled)
        self.assertEqual(scheduled.status, "cancelled")
        self.assertEqual(deliver_due_scheduled_messages(self.db), [])

        with self.assertRaises(ScheduledMessageNotFound):
            cancel_scheduled_message(
                self.db,
                self.conversation.id,
                scheduled.id,
                self.sender.id,
            )

    def test_event_reminder_is_created_once_for_conversation_members(self):
        event = create_timeline_event(
            self.db,
            self.conversation.id,
            self.sender,
            "Project review",
            "Bring the latest draft",
            datetime.now(timezone.utc) + timedelta(minutes=30),
            30,
        )

        self.assertEqual(send_due_timeline_reminders(self.db), 1)
        self.db.refresh(event)
        self.assertIsNotNone(event.reminder_sent_at)
        notifications = self.db.scalars(
            select(Notification).where(
                Notification.conversation_id == self.conversation.id,
                Notification.notification_type == "timeline_reminder",
            )
        ).all()
        self.assertEqual(
            {notification.user_id for notification in notifications},
            {self.sender.id, self.recipient.id},
        )
        self.assertEqual(send_due_timeline_reminders(self.db), 0)

    def test_message_search_date_range_limits_results(self):
        now = datetime.now(timezone.utc)
        before = Message(
            conversation_id=self.conversation.id,
            sender_id=self.sender.id,
            content="planning update",
            created_at=now - timedelta(days=2),
        )
        inside = Message(
            conversation_id=self.conversation.id,
            sender_id=self.sender.id,
            content="planning update",
            created_at=now - timedelta(hours=1),
        )
        after = Message(
            conversation_id=self.conversation.id,
            sender_id=self.sender.id,
            content="planning update",
            created_at=now + timedelta(days=1),
        )
        self.db.add_all([before, inside, after])
        self.db.commit()

        results = get_conversation_messages(
            self.db,
            self.conversation.id,
            self.recipient.id,
            limit=50,
            search="planning",
            start_at=now - timedelta(days=1),
            end_at=now,
        )

        self.assertEqual([row[0].id for row in results], [inside.id])

    def test_message_date_filters_require_timezone_aware_timestamps(self):
        with self.assertRaises(HTTPException) as context:
            asyncio.run(
                list_messages(
                    self.conversation.id,
                    self.recipient,
                    self.db,
                    start_at=datetime.now(),
                )
            )

        self.assertEqual(context.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
