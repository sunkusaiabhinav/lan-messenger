import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, aliased

from app.models.conversation import (
    Conversation,
    ConversationMember,
    GroupConversation,
)
from app.models.message import (
    Message,
    MessageAttachment,
    MessageDeletion,
    MessageEdit,
    MessageReceipt,
    MessageReaction,
    MessageReference,
    MessagePin,
)
from app.models.user import User
from app.services.attachment_storage import (
    get_attachment_path,
    remove_attachment,
    save_attachment,
)
from app.services.notification_service import (
    create_conversation_notifications,
)


logger = logging.getLogger(__name__)


class ConversationNotFound(Exception):
    pass


class MessageNotFound(Exception):
    pass


class MessageActionForbidden(Exception):
    pass


class MessageAlreadyDeleted(Exception):
    pass


class MessageNotDeleted(Exception):
    pass


class MessageUndoExpired(Exception):
    pass


class MessageHasNoText(Exception):
    pass


class MessagePinPermissionDenied(Exception):
    pass


class AttachmentNotFound(Exception):
    pass


class AttachmentFileMissing(Exception):
    pass


def _require_membership(
    db: Session,
    conversation_id: int,
    user_id: int,
) -> None:
    membership = db.scalar(
        select(ConversationMember.conversation_id).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.user_id == user_id,
        )
    )
    if membership is None:
        raise ConversationNotFound


def _can_pin_conversation_messages(
    db: Session,
    conversation_id: int,
    user_id: int,
) -> bool:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise ConversationNotFound
    if conversation.conversation_type != "group":
        return True

    group = db.get(GroupConversation, conversation_id)
    return group is not None and group.created_by == user_id


def get_conversation_pins(
    db: Session,
    conversation_id: int,
    user_id: int,
) -> tuple[list[tuple[MessagePin, Message, str, str]], bool]:
    _require_membership(db, conversation_id, user_id)
    can_pin = _can_pin_conversation_messages(
        db,
        conversation_id,
        user_id,
    )
    pinner = aliased(User)
    rows = db.execute(
        select(
            MessagePin,
            Message,
            User.username,
            pinner.username,
        )
        .join(
            Message,
            (Message.id == MessagePin.message_id)
            & (Message.conversation_id == MessagePin.conversation_id),
        )
        .join(User, User.id == Message.sender_id)
        .join(pinner, pinner.id == MessagePin.pinned_by_id)
        .where(MessagePin.conversation_id == conversation_id)
        .where(
            or_(
                Message.expires_at.is_(None),
                Message.expires_at > datetime.now(timezone.utc),
            )
        )
        .order_by(MessagePin.pinned_at.desc(), MessagePin.message_id.desc())
    ).all()
    return [(row[0], row[1], row[2], row[3]) for row in rows], can_pin


def pin_conversation_message(
    db: Session,
    conversation_id: int,
    message_id: int,
    current_user: User,
) -> tuple[MessagePin, Message, str, str]:
    _require_membership(db, conversation_id, current_user.id)
    if not _can_pin_conversation_messages(
        db,
        conversation_id,
        current_user.id,
    ):
        raise MessagePinPermissionDenied

    message, sender_username, deletion = _get_conversation_message(
        db,
        conversation_id,
        message_id,
    )
    if deletion is not None:
        raise MessageAlreadyDeleted

    pin = db.get(MessagePin, (conversation_id, message_id))
    if pin is not None:
        pinner_username = db.scalar(
            select(User.username).where(User.id == pin.pinned_by_id)
        )
        if pinner_username is None:
            raise RuntimeError("Pinned message owner was not found")
        return pin, message, sender_username, pinner_username

    pin = MessagePin(
        conversation_id=conversation_id,
        message_id=message_id,
        pinned_by_id=current_user.id,
    )
    db.add(pin)
    create_conversation_notifications(
        db,
        conversation_id,
        current_user.id,
        "message_pinned",
        (
            f"{current_user.username} pinned a message: "
            f"{message.content or 'Attachment'}"
        ),
    )
    try:
        db.commit()
        db.refresh(pin)
    except IntegrityError:
        db.rollback()
        existing_pin = db.get(MessagePin, (conversation_id, message_id))
        if existing_pin is not None:
            pinner_username = db.scalar(
                select(User.username).where(
                    User.id == existing_pin.pinned_by_id
                )
            )
            if pinner_username is None:
                raise RuntimeError("Pinned message owner was not found")
            return existing_pin, message, sender_username, pinner_username
        logger.exception(
            "Integrity error while pinning message. Message ID: %s, "
            "conversation ID: %s, user ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while pinning message. Message ID: %s, "
            "conversation ID: %s, user ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise

    return pin, message, sender_username, current_user.username


def unpin_conversation_message(
    db: Session,
    conversation_id: int,
    message_id: int,
    current_user: User,
) -> bool:
    _require_membership(db, conversation_id, current_user.id)
    if not _can_pin_conversation_messages(
        db,
        conversation_id,
        current_user.id,
    ):
        raise MessagePinPermissionDenied

    _get_conversation_message(db, conversation_id, message_id)
    pin = db.get(MessagePin, (conversation_id, message_id))
    if pin is None:
        return False

    db.delete(pin)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while unpinning message. Message ID: %s, "
            "conversation ID: %s, user ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise
    return True


def get_conversation_messages(
    db: Session,
    conversation_id: int,
    user_id: int,
    limit: int,
    before_id: int | None = None,
    search: str | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> list[tuple[Message, str, MessageDeletion | None]]:
    _require_membership(db, conversation_id, user_id)
    current_time = datetime.now(timezone.utc)

    statement = (
        select(Message, User.username, MessageDeletion)
        .join(User, User.id == Message.sender_id)
        .outerjoin(MessageDeletion, MessageDeletion.message_id == Message.id)
        .where(Message.conversation_id == conversation_id)
        .where(
            or_(
                Message.expires_at.is_(None),
                Message.expires_at > current_time,
            )
        )
    )
    if before_id is not None:
        statement = statement.where(Message.id < before_id)
    if search:
        statement = statement.where(Message.content.ilike(f"%{search}%"))
    if start_at is not None:
        statement = statement.where(Message.created_at >= start_at)
    if end_at is not None:
        statement = statement.where(Message.created_at <= end_at)

    rows = db.execute(
        statement.order_by(Message.id.desc()).limit(limit)
    ).all()

    return [(row[0], row[1], row[2]) for row in reversed(rows)]


def create_conversation_message(
    db: Session,
    conversation_id: int,
    current_user: User,
    content: str,
    reply_to_message_id: int | None = None,
    expires_in_seconds: int | None = None,
) -> tuple[Message, str]:
    _require_membership(db, conversation_id, current_user.id)

    reference = None
    if reply_to_message_id is not None:
        source_message, _, deletion = _get_conversation_message(
            db,
            conversation_id,
            reply_to_message_id,
        )
        if deletion is not None:
            raise MessageAlreadyDeleted
        reference = MessageReference(
            source_message_id=source_message.id,
            reference_type="reply",
        )

    message = Message(
        conversation_id=conversation_id,
        sender_id=current_user.id,
        content=content,
        expires_at=(
            datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds)
            if expires_in_seconds is not None
            else None
        ),
    )
    db.add(message)

    try:
        if reference is not None:
            db.flush()
            reference.message_id = message.id
            db.add(reference)
        create_conversation_notifications(
            db,
            conversation_id,
            current_user.id,
            "message",
            f"{current_user.username}: {content}",
        )
        db.commit()
        db.refresh(message)
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while saving message. Conversation ID: %s, "
            "sender ID: %s",
            conversation_id,
            current_user.id,
        )
        raise

    logger.info(
        "Message saved. Message ID: %s, conversation ID: %s, sender ID: %s",
        message.id,
        conversation_id,
        current_user.id,
    )
    return message, current_user.username


def edit_conversation_message(
    db: Session,
    conversation_id: int,
    message_id: int,
    current_user: User,
    content: str,
) -> tuple[Message, str, datetime]:
    _require_membership(db, conversation_id, current_user.id)
    message, sender_username, deletion = _get_conversation_message(
        db,
        conversation_id,
        message_id,
    )
    if message.sender_id != current_user.id:
        raise MessageActionForbidden
    if deletion is not None:
        raise MessageAlreadyDeleted

    edited_at = datetime.now(timezone.utc)
    message.content = content
    edit = db.get(MessageEdit, message.id)
    if edit is None:
        db.add(MessageEdit(message_id=message.id, edited_at=edited_at))
    else:
        edit.edited_at = edited_at

    try:
        db.commit()
        db.refresh(message)
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while editing message. Message ID: %s, "
            "conversation ID: %s, user ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise

    logger.info(
        "Message edited. Message ID: %s, conversation ID: %s, user ID: %s",
        message_id,
        conversation_id,
        current_user.id,
    )
    return message, sender_username, edited_at


def forward_conversation_message(
    db: Session,
    source_conversation_id: int,
    target_conversation_id: int,
    message_id: int,
    current_user: User,
) -> tuple[Message, str]:
    _require_membership(db, source_conversation_id, current_user.id)
    _require_membership(db, target_conversation_id, current_user.id)
    source_message, _, deletion = _get_conversation_message(
        db,
        source_conversation_id,
        message_id,
    )
    if deletion is not None:
        raise MessageAlreadyDeleted
    source_attachments = db.scalars(
        select(MessageAttachment).where(
            MessageAttachment.message_id == source_message.id
        )
    ).all()
    if not source_message.content and not source_attachments:
        raise MessageHasNoText

    message = Message(
        conversation_id=target_conversation_id,
        sender_id=current_user.id,
        content=source_message.content,
        expires_at=source_message.expires_at,
    )
    db.add(message)
    copied_storage_keys: list[str] = []
    try:
        db.flush()
        for source_attachment in source_attachments:
            attachment_content = get_attachment_path(
                source_attachment.storage_key
            ).read_bytes()
            storage_key = uuid.uuid4().hex
            save_attachment(storage_key, attachment_content)
            copied_storage_keys.append(storage_key)
            db.add(
                MessageAttachment(
                    message_id=message.id,
                    storage_key=storage_key,
                    filename=source_attachment.filename,
                    media_type=source_attachment.media_type,
                    size_bytes=source_attachment.size_bytes,
                )
            )
        db.add(
            MessageReference(
                message_id=message.id,
                source_message_id=source_message.id,
                reference_type="forward",
            )
        )
        create_conversation_notifications(
            db,
            target_conversation_id,
            current_user.id,
            "message",
            (
                f"{current_user.username}: {source_message.content}"
                if source_message.content
                else f"{current_user.username} forwarded an attachment"
            ),
        )
        db.commit()
        db.refresh(message)
    except OSError:
        db.rollback()
        for storage_key in copied_storage_keys:
            try:
                remove_attachment(storage_key)
            except OSError:
                logger.exception(
                    "Could not remove incomplete forwarded attachment. "
                    "Storage key: %s",
                    storage_key,
                )
        logger.exception(
            "Filesystem error while forwarding message. Message ID: %s, "
            "source conversation ID: %s, target conversation ID: %s, "
            "user ID: %s",
            message_id,
            source_conversation_id,
            target_conversation_id,
            current_user.id,
        )
        raise
    except SQLAlchemyError:
        db.rollback()
        for storage_key in copied_storage_keys:
            try:
                remove_attachment(storage_key)
            except OSError:
                logger.exception(
                    "Could not remove forwarded attachment after database "
                    "failure. Storage key: %s",
                    storage_key,
                )
        logger.exception(
            "Database error while forwarding message. Message ID: %s, "
            "source conversation ID: %s, target conversation ID: %s, "
            "user ID: %s",
            message_id,
            source_conversation_id,
            target_conversation_id,
            current_user.id,
        )
        raise

    logger.info(
        "Message forwarded. Source message ID: %s, new message ID: %s, "
        "target conversation ID: %s, user ID: %s",
        message_id,
        message.id,
        target_conversation_id,
        current_user.id,
    )
    return message, current_user.username


def toggle_message_reaction(
    db: Session,
    conversation_id: int,
    message_id: int,
    current_user: User,
    emoji: str,
) -> tuple[Message, str]:
    _require_membership(db, conversation_id, current_user.id)
    message, sender_username, deletion = _get_conversation_message(
        db,
        conversation_id,
        message_id,
    )
    if deletion is not None:
        raise MessageAlreadyDeleted

    reaction = db.scalar(
        select(MessageReaction).where(
            MessageReaction.message_id == message_id,
            MessageReaction.user_id == current_user.id,
            MessageReaction.emoji == emoji,
        )
    )
    if reaction is None:
        db.add(
            MessageReaction(
                message_id=message_id,
                user_id=current_user.id,
                emoji=emoji,
            )
        )
    else:
        db.delete(reaction)

    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while toggling reaction. Message ID: %s, "
            "conversation ID: %s, user ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise

    logger.info(
        "Message reaction toggled. Message ID: %s, conversation ID: %s, "
        "user ID: %s",
        message_id,
        conversation_id,
        current_user.id,
    )
    return message, sender_username


def mark_message_receipts(
    db: Session,
    conversation_id: int,
    user_id: int,
    message_ids: list[int],
    status: str,
) -> list[int]:
    _require_membership(db, conversation_id, user_id)
    if status not in {"delivered", "read"}:
        raise ValueError("Invalid message receipt status")
    if not message_ids:
        return []

    messages = db.scalars(
        select(Message).where(
            Message.id.in_(set(message_ids)),
            Message.conversation_id == conversation_id,
            Message.sender_id != user_id,
        )
    ).all()
    now = datetime.now(timezone.utc)
    for message in messages:
        receipt = db.scalar(
            select(MessageReceipt).where(
                MessageReceipt.message_id == message.id,
                MessageReceipt.user_id == user_id,
            )
        )
        if receipt is None:
            receipt = MessageReceipt(
                message_id=message.id,
                user_id=user_id,
                status=status,
                delivered_at=now,
                read_at=now if status == "read" else None,
            )
            db.add(receipt)
            continue

        if receipt.delivered_at is None:
            receipt.delivered_at = now
        if status == "read":
            receipt.status = "read"
            receipt.read_at = receipt.read_at or now

    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while updating message receipts. "
            "Conversation ID: %s, user ID: %s",
            conversation_id,
            user_id,
        )
        raise

    return [message.id for message in messages]


def _safe_attachment_filename(filename: str) -> str:
    filename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    filename = "".join(
        character
        for character in filename
        if character.isprintable() and ord(character) >= 32
    )
    filename = filename.strip().strip(".")
    return filename[:255] or "attachment"


def _detect_safe_image_type(content: bytes) -> str:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if (
        len(content) >= 12
        and content[:4] == b"RIFF"
        and content[8:12] == b"WEBP"
    ):
        return "image/webp"
    return "application/octet-stream"


def create_message_attachment(
    db: Session,
    conversation_id: int,
    current_user: User,
    filename: str,
    content: bytes,
    expires_in_seconds: int | None = None,
) -> tuple[Message, str, MessageAttachment]:
    _require_membership(db, conversation_id, current_user.id)
    if not content:
        raise ValueError("Attachment cannot be empty")

    safe_filename = _safe_attachment_filename(filename)
    storage_key = uuid.uuid4().hex
    message = Message(
        conversation_id=conversation_id,
        sender_id=current_user.id,
        content="",
        expires_at=(
            datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds)
            if expires_in_seconds is not None
            else None
        ),
    )
    try:
        save_attachment(storage_key, content)
        db.add(message)
        db.flush()
        attachment = MessageAttachment(
            message_id=message.id,
            storage_key=storage_key,
            filename=safe_filename,
            media_type=_detect_safe_image_type(content),
            size_bytes=len(content),
        )
        db.add(attachment)
        create_conversation_notifications(
            db,
            conversation_id,
            current_user.id,
            "attachment",
            f"{current_user.username} sent an attachment",
        )
        db.commit()
        db.refresh(message)
        db.refresh(attachment)
    except OSError:
        db.rollback()
        logger.exception(
            "Filesystem error while saving attachment. Conversation ID: %s, "
            "sender ID: %s",
            conversation_id,
            current_user.id,
        )
        try:
            remove_attachment(storage_key)
        except OSError:
            logger.exception(
                "Could not remove incomplete attachment upload. "
                "Storage key: %s",
                storage_key,
            )
        raise
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while saving attachment. Conversation ID: %s, "
            "sender ID: %s",
            conversation_id,
            current_user.id,
        )
        try:
            remove_attachment(storage_key)
        except OSError:
            logger.exception(
                "Could not remove attachment after database failure. "
                "Storage key: %s",
                storage_key,
            )
        raise

    logger.info(
        "Message attachment saved. Message ID: %s, attachment ID: %s, "
        "conversation ID: %s, sender ID: %s, size: %s",
        message.id,
        attachment.id,
        conversation_id,
        current_user.id,
        attachment.size_bytes,
    )
    return message, current_user.username, attachment


def get_conversation_attachment(
    db: Session,
    conversation_id: int,
    message_id: int,
    attachment_id: int,
    user_id: int,
) -> tuple[MessageAttachment, Path]:
    _require_membership(db, conversation_id, user_id)
    attachment = db.scalar(
        select(MessageAttachment)
        .join(Message, Message.id == MessageAttachment.message_id)
        .outerjoin(
            MessageDeletion,
            MessageDeletion.message_id == Message.id,
        )
        .where(
            MessageAttachment.id == attachment_id,
            Message.id == message_id,
            Message.conversation_id == conversation_id,
            MessageDeletion.message_id.is_(None),
        )
    )
    if attachment is None:
        raise AttachmentNotFound

    path = get_attachment_path(attachment.storage_key)
    if not path.is_file():
        raise AttachmentFileMissing
    return attachment, path


def expire_disappearing_messages(
    db: Session,
    now: datetime | None = None,
) -> list[tuple[int, int]]:
    current_time = now or datetime.now(timezone.utc)
    expired = db.execute(
        select(Message.id, Message.conversation_id)
        .where(Message.expires_at.is_not(None))
        .where(Message.expires_at <= current_time)
    ).all()
    if not expired:
        return []

    expired_messages = [(row[0], row[1]) for row in expired]
    message_ids = [message_id for message_id, _ in expired_messages]
    attachments = db.scalars(
        select(MessageAttachment).where(
            MessageAttachment.message_id.in_(message_ids)
        )
    ).all()

    for attachment in attachments:
        try:
            remove_attachment(attachment.storage_key)
        except OSError:
            logger.exception(
                "Could not remove expired disappearing attachment. "
                "Attachment ID: %s, message ID: %s",
                attachment.id,
                attachment.message_id,
            )

    expired_message_objects = db.scalars(
        select(Message).where(Message.id.in_(message_ids))
    ).all()
    for message in expired_message_objects:
        db.delete(message)

    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to expire disappearing messages")
        raise

    return [
        (conversation_id, message_id)
        for message_id, conversation_id in expired_messages
    ]


def expire_deleted_message_backups(
    db: Session,
    now: datetime | None = None,
) -> int:
    current_time = now or datetime.now(timezone.utc)
    expired_message_ids = list(
        db.scalars(
            select(MessageDeletion.message_id)
            .where(MessageDeletion.undo_until <= current_time)
            .where(
                or_(
                    MessageDeletion.original_content.is_not(None),
                    MessageDeletion.message_id.in_(
                        select(MessageAttachment.message_id)
                    ),
                )
            )
        ).all()
    )
    if not expired_message_ids:
        return 0

    expired_attachments = db.scalars(
        select(MessageAttachment).where(
            MessageAttachment.message_id.in_(expired_message_ids)
        )
    ).all()
    result = db.execute(
        update(MessageDeletion)
        .where(
            MessageDeletion.message_id.in_(expired_message_ids),
            MessageDeletion.undo_until <= current_time,
            MessageDeletion.original_content.is_not(None),
        )
        .values(original_content=None)
    )
    db.commit()

    removed_attachments = 0
    for attachment in expired_attachments:
        try:
            remove_attachment(attachment.storage_key)
        except OSError:
            logger.exception(
                "Could not remove expired message attachment. "
                "Attachment ID: %s, message ID: %s",
                attachment.id,
                attachment.message_id,
            )
            continue

        db.delete(attachment)
        removed_attachments += 1

    if removed_attachments:
        db.commit()

    return result.rowcount or 0


def _get_conversation_message(
    db: Session,
    conversation_id: int,
    message_id: int,
) -> tuple[Message, str, MessageDeletion | None]:
    row = db.execute(
        select(Message, User.username, MessageDeletion)
        .join(User, User.id == Message.sender_id)
        .outerjoin(MessageDeletion, MessageDeletion.message_id == Message.id)
        .where(
            Message.id == message_id,
            Message.conversation_id == conversation_id,
        )
    ).first()
    if row is None:
        raise MessageNotFound
    message = row[0]
    if (
        message.expires_at is not None
        and message.expires_at <= datetime.now(timezone.utc)
    ):
        raise MessageNotFound

    return message, row[1], row[2]


def delete_conversation_message(
    db: Session,
    conversation_id: int,
    message_id: int,
    current_user: User,
) -> tuple[Message, str, MessageDeletion]:
    _require_membership(db, conversation_id, current_user.id)
    expire_deleted_message_backups(db)
    message, sender_username, deletion = _get_conversation_message(
        db,
        conversation_id,
        message_id,
    )
    if message.sender_id != current_user.id:
        raise MessageActionForbidden
    if deletion is not None:
        raise MessageAlreadyDeleted

    deleted_at = datetime.now(timezone.utc)
    deletion = MessageDeletion(
        message_id=message.id,
        deleted_at=deleted_at,
        undo_until=deleted_at + timedelta(minutes=10),
        original_content=message.content,
    )
    message.content = ""
    pin = db.get(MessagePin, (conversation_id, message.id))
    if pin is not None:
        db.delete(pin)
    db.add(deletion)

    try:
        db.commit()
        db.refresh(message)
        db.refresh(deletion)
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while deleting message. Message ID: %s, "
            "conversation ID: %s, sender ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise

    logger.info(
        "Message deleted for everyone. Message ID: %s, conversation ID: %s, "
        "sender ID: %s, undo deadline: %s",
        message.id,
        conversation_id,
        current_user.id,
        deletion.undo_until.isoformat(),
    )
    return message, sender_username, deletion


def undo_conversation_message_deletion(
    db: Session,
    conversation_id: int,
    message_id: int,
    current_user: User,
) -> tuple[Message, str]:
    _require_membership(db, conversation_id, current_user.id)
    expire_deleted_message_backups(db)
    message, sender_username, deletion = _get_conversation_message(
        db,
        conversation_id,
        message_id,
    )
    if message.sender_id != current_user.id:
        raise MessageActionForbidden
    if deletion is None:
        raise MessageNotDeleted
    if deletion.original_content is None:
        raise MessageUndoExpired

    message.content = deletion.original_content
    db.delete(deletion)

    try:
        db.commit()
        db.refresh(message)
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while restoring message. Message ID: %s, "
            "conversation ID: %s, sender ID: %s",
            message_id,
            conversation_id,
            current_user.id,
        )
        raise

    logger.info(
        "Message deletion undone. Message ID: %s, conversation ID: %s, "
        "sender ID: %s",
        message.id,
        conversation_id,
        current_user.id,
    )
    return message, sender_username
