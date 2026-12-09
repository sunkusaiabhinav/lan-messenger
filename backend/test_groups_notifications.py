import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.conversation import (
    ConversationMember,
    GroupConversation,
)
from app.models.user import User
from app.services.conversation_service import (
    GroupPermissionDenied,
    add_group_member,
    create_group_conversation,
    leave_group_conversation,
    list_group_members,
    remove_group_member,
)
from app.services.message_service import create_conversation_message
from app.services.notification_service import (
    list_user_notifications,
    mark_conversation_notifications_read,
    mark_notification_read,
)


class GroupAndNotificationTests(unittest.TestCase):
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
        self.invitee = User(
            username="invitee",
            email="invitee@example.com",
            hashed_password="not-a-real-password-hash",
        )
        self.db.add_all([self.admin, self.member, self.invitee])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_group_creation_invitation_read_and_admin_transfer(self):
        conversation, group, member_count = create_group_conversation(
            self.db,
            self.admin,
            "Project room",
            [self.member.id],
        )
        self.assertEqual(group.name, "Project room")
        self.assertEqual(member_count, 2)

        notifications, unread_count = list_user_notifications(
            self.db,
            self.member.id,
            limit=50,
        )
        self.assertEqual(unread_count, 1)
        self.assertEqual(notifications[0].notification_type, "group_invite")
        mark_notification_read(
            self.db,
            notifications[0].id,
            self.member.id,
        )

        add_group_member(
            self.db,
            conversation.id,
            self.admin,
            self.invitee.id,
        )
        _, members = list_group_members(
            self.db,
            self.member.id,
            conversation.id,
        )
        self.assertEqual(len(members), 3)

        leave_group_conversation(
            self.db,
            conversation.id,
            self.admin,
        )
        updated_group = self.db.get(GroupConversation, conversation.id)
        self.assertEqual(updated_group.created_by, self.member.id)
        self.assertIsNone(
            self.db.get(
                ConversationMember,
                (conversation.id, self.admin.id),
            )
        )

    def test_only_admin_can_manage_members_and_leave_is_allowed(self):
        conversation, _, _ = create_group_conversation(
            self.db,
            self.admin,
            "Private group",
            [self.member.id],
        )
        with self.assertRaises(GroupPermissionDenied):
            remove_group_member(
                self.db,
                conversation.id,
                self.member,
                self.invitee.id,
            )

        remove_group_member(
            self.db,
            conversation.id,
            self.admin,
            self.member.id,
        )
        self.assertIsNone(
            self.db.get(
                ConversationMember,
                (conversation.id, self.member.id),
            )
        )

    def test_new_messages_notify_members_and_opening_group_marks_read(self):
        conversation, _, _ = create_group_conversation(
            self.db,
            self.admin,
            "Notification group",
            [self.member.id],
        )
        create_conversation_message(
            self.db,
            conversation.id,
            self.admin,
            "A new group message",
        )
        notifications, unread_count = list_user_notifications(
            self.db,
            self.member.id,
            limit=50,
        )

        self.assertEqual(unread_count, 2)
        self.assertTrue(
            any(
                notification.notification_type == "message"
                and "A new group message" in notification.summary
                for notification in notifications
            )
        )

        self.assertEqual(
            mark_conversation_notifications_read(
                self.db,
                conversation.id,
                self.member.id,
            ),
            2,
        )
        _, unread_count = list_user_notifications(
            self.db,
            self.member.id,
            limit=50,
        )
        self.assertEqual(unread_count, 0)


if __name__ == "__main__":
    unittest.main()
