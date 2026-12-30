import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database import Base
from app.models.conversation import Conversation, ConversationMember
from app.models.message import (
    Message,
    MessageAttachment,
    MessageDeletion,
    MessageEdit,
    MessageReceipt,
    MessageReaction,
    MessageReference,
)
from app.models.user import User
from app.services.message_service import (
    AttachmentNotFound,
    MessageActionForbidden,
    MessageUndoExpired,
    create_message_attachment,
    create_conversation_message,
    delete_conversation_message,
    edit_conversation_message,
    expire_deleted_message_backups,
    expire_disappearing_messages,
    forward_conversation_message,
    get_conversation_attachment,
    get_conversation_messages,
    mark_message_receipts,
    toggle_message_reaction,
    undo_conversation_message_deletion,
)


class MessageDeletionTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        self.db = self.session_factory()
        self.storage_directory = TemporaryDirectory()
        self.storage_path_patch = patch.object(
            settings,
            "ATTACHMENT_STORAGE_PATH",
            Path(self.storage_directory.name),
        )
        self.storage_path_patch.start()

        self.sender = User(
            username="sender",
            email="sender@example.com",
            hashed_password="not-a-real-password-hash",
        )
        self.receiver = User(
            username="receiver",
            email="receiver@example.com",
            hashed_password="not-a-real-password-hash",
        )
        self.conversation = Conversation(conversation_type="direct")
        self.db.add_all([self.sender, self.receiver, self.conversation])
        self.db.flush()
        self.db.add_all(
            [
                ConversationMember(
                    conversation_id=self.conversation.id,
                    user_id=self.sender.id,
                ),
                ConversationMember(
                    conversation_id=self.conversation.id,
                    user_id=self.receiver.id,
                ),
            ]
        )
        self.message = Message(
            conversation_id=self.conversation.id,
            sender_id=self.sender.id,
            content="Original message",
        )
        self.db.add(self.message)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        self.storage_path_patch.stop()
        self.storage_directory.cleanup()

    def test_delete_redacts_for_everyone_and_exposes_ten_minute_undo(self):
        message, username, deletion = delete_conversation_message(
            self.db,
            self.conversation.id,
            self.message.id,
            self.sender,
        )

        self.assertEqual(username, "sender")
        self.assertEqual(message.content, "")
        self.assertEqual(deletion.original_content, "Original message")
        self.assertEqual(
            deletion.undo_until - deletion.deleted_at,
            timedelta(minutes=10),
        )

        listed = get_conversation_messages(
            self.db,
            self.conversation.id,
            self.receiver.id,
            limit=50,
        )
        self.assertEqual(listed[0][0].content, "")
        self.assertIsNotNone(listed[0][2])

    def test_sender_can_undo_deletion(self):
        delete_conversation_message(
            self.db,
            self.conversation.id,
            self.message.id,
            self.sender,
        )

        message, username = undo_conversation_message_deletion(
            self.db,
            self.conversation.id,
            self.message.id,
            self.sender,
        )

        self.assertEqual(username, "sender")
        self.assertEqual(message.content, "Original message")
        self.assertIsNone(self.db.get(MessageDeletion, self.message.id))

    def test_sender_can_edit_and_search_message(self):
        edited, username, edited_at = edit_conversation_message(
            self.db,
            self.conversation.id,
            self.message.id,
            self.sender,
            "Updated content",
        )

        self.assertEqual(username, "sender")
        self.assertEqual(edited.content, "Updated content")
        persisted_edit = self.db.get(MessageEdit, self.message.id).edited_at
        self.assertEqual(
            persisted_edit.replace(tzinfo=timezone.utc),
            edited_at,
        )
        matching = get_conversation_messages(
            self.db,
            self.conversation.id,
            self.receiver.id,
            limit=50,
            search="UPDATED",
        )
        self.assertEqual([row[0].id for row in matching], [self.message.id])

    def test_disappearing_message_expires_and_is_removed(self):
        message, _ = create_conversation_message(
            self.db,
            self.conversation.id,
            self.sender,
            "Temporary message",
            expires_in_seconds=30,
        )

        self.assertIsNotNone(message.expires_at)
        self.assertGreater(
            message.expires_at.replace(tzinfo=timezone.utc),
            datetime.now(timezone.utc),
        )

        message.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.db.commit()
        expired = expire_disappearing_messages(self.db)

        self.assertEqual(
            expired,
            [(self.conversation.id, message.id)],
        )
        self.assertIsNone(self.db.get(Message, message.id))

    def test_message_history_pages_backwards_by_message_id(self):
        self.db.add_all(
            [
                Message(
                    conversation_id=self.conversation.id,
                    sender_id=self.sender.id,
                    content=f"Page message {index}",
                )
                for index in range(4)
            ]
        )
        self.db.commit()

        latest_page = get_conversation_messages(
            self.db,
            self.conversation.id,
            self.receiver.id,
            limit=2,
        )
        older_page = get_conversation_messages(
            self.db,
            self.conversation.id,
            self.receiver.id,
            limit=2,
            before_id=latest_page[0][0].id,
        )

        self.assertEqual(len(latest_page), 2)
        self.assertEqual(len(older_page), 2)
        self.assertLess(older_page[-1][0].id, latest_page[0][0].id)

    def test_reply_and_forward_references_are_stored(self):
        reply, _ = create_conversation_message(
            self.db,
            self.conversation.id,
            self.receiver,
            "A reply",
            reply_to_message_id=self.message.id,
        )
        forwarded, _ = forward_conversation_message(
            self.db,
            self.conversation.id,
            self.conversation.id,
            self.message.id,
            self.sender,
        )

        reply_reference = self.db.get(MessageReference, reply.id)
        forward_reference = self.db.get(MessageReference, forwarded.id)
        self.assertEqual(reply_reference.source_message_id, self.message.id)
        self.assertEqual(reply_reference.reference_type, "reply")
        self.assertEqual(forward_reference.source_message_id, self.message.id)
        self.assertEqual(forward_reference.reference_type, "forward")
        self.assertEqual(forwarded.content, self.message.content)

    def test_reaction_toggle_adds_and_removes_user_reaction(self):
        toggle_message_reaction(
            self.db,
            self.conversation.id,
            self.message.id,
            self.receiver,
            "👍",
        )
        reaction = self.db.scalar(
            select(MessageReaction).where(
                MessageReaction.message_id == self.message.id,
                MessageReaction.user_id == self.receiver.id,
            )
        )
        self.assertIsNotNone(reaction)

        toggle_message_reaction(
            self.db,
            self.conversation.id,
            self.message.id,
            self.receiver,
            "👍",
        )
        self.assertIsNone(
            self.db.scalar(
                select(MessageReaction).where(
                    MessageReaction.message_id == self.message.id,
                    MessageReaction.user_id == self.receiver.id,
                )
            )
        )

    def test_read_receipt_is_persisted_only_for_incoming_messages(self):
        marked = mark_message_receipts(
            self.db,
            self.conversation.id,
            self.receiver.id,
            [self.message.id],
            "read",
        )
        receipt = self.db.scalar(
            select(MessageReceipt).where(
                MessageReceipt.message_id == self.message.id,
                MessageReceipt.user_id == self.receiver.id,
            )
        )

        self.assertEqual(marked, [self.message.id])
        self.assertEqual(receipt.status, "read")
        self.assertIsNotNone(receipt.delivered_at)
        self.assertIsNotNone(receipt.read_at)
        self.assertEqual(
            mark_message_receipts(
                self.db,
                self.conversation.id,
                self.sender.id,
                [self.message.id],
                "read",
            ),
            [],
        )

    def test_only_sender_can_delete_or_undo(self):
        with self.assertRaises(MessageActionForbidden):
            delete_conversation_message(
                self.db,
                self.conversation.id,
                self.message.id,
                self.receiver,
            )

        delete_conversation_message(
            self.db,
            self.conversation.id,
            self.message.id,
            self.sender,
        )
        with self.assertRaises(MessageActionForbidden):
            undo_conversation_message_deletion(
                self.db,
                self.conversation.id,
                self.message.id,
                self.receiver,
            )

    def test_expired_undo_window_permanently_redacts_original_content(self):
        delete_conversation_message(
            self.db,
            self.conversation.id,
            self.message.id,
            self.sender,
        )
        deletion = self.db.get(MessageDeletion, self.message.id)
        deletion.undo_until = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.db.commit()

        with self.assertRaises(MessageUndoExpired):
            undo_conversation_message_deletion(
                self.db,
                self.conversation.id,
                self.message.id,
                self.sender,
            )

        deletion = self.db.get(MessageDeletion, self.message.id)
        self.assertIsNone(deletion.original_content)
        self.assertEqual(self.db.get(Message, self.message.id).content, "")

    def test_attachment_is_member_only_and_image_type_is_verified(self):
        image_bytes = b"\x89PNG\r\n\x1a\nimage-data"
        message, username, attachment = create_message_attachment(
            self.db,
            self.conversation.id,
            self.sender,
            r"..\preview.png",
            image_bytes,
        )

        self.assertEqual(username, "sender")
        self.assertEqual(message.content, "")
        self.assertEqual(attachment.filename, "preview.png")
        self.assertEqual(attachment.media_type, "image/png")
        stored_attachment, path = get_conversation_attachment(
            self.db,
            self.conversation.id,
            message.id,
            attachment.id,
            self.receiver.id,
        )
        self.assertEqual(stored_attachment.id, attachment.id)
        self.assertEqual(path.read_bytes(), image_bytes)

        forwarded_message, _ = forward_conversation_message(
            self.db,
            self.conversation.id,
            self.conversation.id,
            message.id,
            self.sender,
        )
        forwarded_attachment = self.db.scalar(
            select(MessageAttachment).where(
                MessageAttachment.message_id == forwarded_message.id
            )
        )
        forwarded_attachment, forwarded_path = get_conversation_attachment(
            self.db,
            self.conversation.id,
            forwarded_message.id,
            forwarded_attachment.id,
            self.receiver.id,
        )
        self.assertNotEqual(
            forwarded_attachment.storage_key,
            attachment.storage_key,
        )
        self.assertEqual(forwarded_path.read_bytes(), image_bytes)

        delete_conversation_message(
            self.db,
            self.conversation.id,
            message.id,
            self.sender,
        )
        with self.assertRaises(AttachmentNotFound):
            get_conversation_attachment(
                self.db,
                self.conversation.id,
                message.id,
                attachment.id,
                self.receiver.id,
            )

    def test_expired_delete_purges_attachment_file_and_metadata(self):
        _, _, attachment = create_message_attachment(
            self.db,
            self.conversation.id,
            self.sender,
            "document.bin",
            b"file-content",
        )
        _, path = get_conversation_attachment(
            self.db,
            self.conversation.id,
            attachment.message_id,
            attachment.id,
            self.receiver.id,
        )
        delete_conversation_message(
            self.db,
            self.conversation.id,
            attachment.message_id,
            self.sender,
        )
        deletion = self.db.get(MessageDeletion, attachment.message_id)
        deletion.undo_until = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.db.commit()

        self.assertEqual(expire_deleted_message_backups(self.db), 1)

        self.db.expire_all()
        self.assertFalse(path.exists())
        self.assertIsNone(
            self.db.get(MessageAttachment, attachment.id)
        )


if __name__ == "__main__":
    unittest.main()
