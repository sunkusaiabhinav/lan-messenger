import logging

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.conversation import ConversationMember
from app.models.message import Message
from app.models.user import User


logger = logging.getLogger(__name__)


class ConversationNotFound(Exception):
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


def get_conversation_messages(
    db: Session,
    conversation_id: int,
    user_id: int,
    limit: int,
    before_id: int | None = None,
) -> list[tuple[Message, str]]:
    _require_membership(db, conversation_id, user_id)

    statement = (
        select(Message, User.username)
        .join(User, User.id == Message.sender_id)
        .where(Message.conversation_id == conversation_id)
    )
    if before_id is not None:
        statement = statement.where(Message.id < before_id)

    rows = db.execute(
        statement.order_by(Message.id.desc()).limit(limit)
    ).all()

    return [(row[0], row[1]) for row in reversed(rows)]


def create_conversation_message(
    db: Session,
    conversation_id: int,
    current_user: User,
    content: str,
) -> tuple[Message, str]:
    _require_membership(db, conversation_id, current_user.id)

    message = Message(
        conversation_id=conversation_id,
        sender_id=current_user.id,
        content=content,
    )
    db.add(message)

    try:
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
