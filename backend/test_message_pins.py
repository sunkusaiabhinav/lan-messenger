import unittest

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.conversation import Conversation, ConversationMember
from app.models.message import Message, MessagePin
from app.models.notification import Notification
from app.models.user import User
from app.services.conversation_service import create_group_conversation
from app.services.message_service import (
    MessageAlreadyDeleted,
    MessagePinPermissionDenied,
    delete_conversation_message,
    get_conversation_pins,
    pin_conversation_message,
    unpin_conversation_message,
)


class MessagePinTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        self.db = self.session_factory()
        self.admin = User(
            username="admin",
            email="admin@example.com",
            hashed_password="not-a-real-password-hash",
        )
        self.member = User(
            username="member",
            email="member@example.com",
            hashed_password="not-a-real-password-hash",
        )
        self.other = User(
            username="other",
            email="other@example.com",
            hashed_password="not-a-real-password-hash",
        )
        self.db.add_all([self.admin, self.member, self.other])
        self.db.flush()

        self.direct = Conversation(conversation_type="direct")
        self.db.add(self.direct)
        self.db.flush()
        self.db.add_all(
            [
                ConversationMember(
                    conversation_id=self.direct.id,
                    user_id=self.admin.id,
                ),
                ConversationMember(
                    conversation_id=self.direct.id,
                    user_id=self.member.id,
                ),
            ]
        )
        self.direct_message = Message(
            conversation_id=self.direct.id,
            sender_id=self.admin.id,
            content="Important direct message",
        )
        self.db.add(self.direct_message)
        self.db.commit()

        self.group, _, _ = create_group_conversation(
            self.db,
            self.admin,
            "Project group",
            [self.member.id, self.other.id],
        )
        self.group_message = Message(
            conversation_id=self.group.id,
            sender_id=self.member.id,
            content="Important group message",
        )
        self.db.add(self.group_message)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_both_direct_participants_can_pin_and_unpin(self):
        pin, message, sender, pinner = pin_conversation_message(
            self.db,
            self.direct.id,
            self.direct_message.id,
            self.member,
        )

        self.assertEqual(message.id, self.direct_message.id)
        self.assertEqual(sender, "admin")
        self.assertEqual(pinner, "member")
        self.assertEqual(pin.pinned_by_id, self.member.id)

        pins, can_admin_pin = get_conversation_pins(
            self.db,
            self.direct.id,
            self.admin.id,
        )
        self.assertTrue(can_admin_pin)
        self.assertEqual(pins[0][3], "member")

        self.assertTrue(
            unpin_conversation_message(
                self.db,
                self.direct.id,
                self.direct_message.id,
                self.admin,
            )
        )
        pin_conversation_message(
            self.db,
            self.direct.id,
            self.direct_message.id,
            self.admin,
        )
        self.assertTrue(
            unpin_conversation_message(
                self.db,
                self.direct.id,
                self.direct_message.id,
                self.member,
            )
        )
        self.assertEqual(
            get_conversation_pins(
                self.db,
                self.direct.id,
                self.member.id,
            )[0],
            [],
        )

    def test_pin_notifies_other_members_and_repeated_pin_is_idempotent(self):
        pin_conversation_message(
            self.db,
            self.direct.id,
            self.direct_message.id,
            self.admin,
        )
        pin_conversation_message(
            self.db,
            self.direct.id,
            self.direct_message.id,
            self.admin,
        )

        notification_count = self.db.scalar(
            select(func.count(Notification.id)).where(
                Notification.conversation_id == self.direct.id,
                Notification.notification_type == "message_pinned",
            )
        )
        pin_count = self.db.scalar(
            select(func.count()).select_from(MessagePin).where(
                MessagePin.conversation_id == self.direct.id
            )
        )
        self.assertEqual(notification_count, 1)
        self.assertEqual(pin_count, 1)
        recipient_notification = self.db.scalar(
            select(Notification).where(
                Notification.conversation_id == self.direct.id,
                Notification.notification_type == "message_pinned",
                Notification.user_id == self.member.id,
            )
        )
        self.assertIn("Important direct message", recipient_notification.summary)
        self.assertIsNone(
            self.db.scalar(
                select(Notification).where(
                    Notification.conversation_id == self.direct.id,
                    Notification.notification_type == "message_pinned",
                    Notification.user_id == self.admin.id,
                )
            )
        )

    def test_only_group_admin_can_pin_or_unpin(self):
        with self.assertRaises(MessagePinPermissionDenied):
            pin_conversation_message(
                self.db,
                self.group.id,
                self.group_message.id,
                self.member,
            )

        pins, can_member_pin = get_conversation_pins(
            self.db,
            self.group.id,
            self.member.id,
        )
        self.assertEqual(pins, [])
        self.assertFalse(can_member_pin)

        pin_conversation_message(
            self.db,
            self.group.id,
            self.group_message.id,
            self.admin,
        )
        with self.assertRaises(MessagePinPermissionDenied):
            unpin_conversation_message(
                self.db,
                self.group.id,
                self.group_message.id,
                self.member,
            )

        self.assertTrue(
            unpin_conversation_message(
                self.db,
                self.group.id,
                self.group_message.id,
                self.admin,
            )
        )

    def test_deleting_message_clears_pin_and_deleted_message_cannot_be_pinned(self):
        pin_conversation_message(
            self.db,
            self.direct.id,
            self.direct_message.id,
            self.admin,
        )
        delete_conversation_message(
            self.db,
            self.direct.id,
            self.direct_message.id,
            self.admin,
        )

        self.assertIsNone(
            self.db.get(
                MessagePin,
                (self.direct.id, self.direct_message.id),
            )
        )
        with self.assertRaises(MessageAlreadyDeleted):
            pin_conversation_message(
                self.db,
                self.direct.id,
                self.direct_message.id,
                self.admin,
            )


if __name__ == "__main__":
    unittest.main()
