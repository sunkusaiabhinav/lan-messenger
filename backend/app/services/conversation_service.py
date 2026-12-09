import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.conversation import Conversation, ConversationMember
from app.models.user import User


logger = logging.getLogger(__name__)


class UserNotFound(Exception):
    pass


class CannotMessageSelf(Exception):
    pass


class ConversationNotFound(Exception):
    pass


def _direct_key(first_user_id: int, second_user_id: int) -> str:
    user_ids = sorted((first_user_id, second_user_id))
    return f"direct:{user_ids[0]}:{user_ids[1]}"


def _find_direct_conversation(
    db: Session,
    current_user_id: int,
    other_user_id: int,
    direct_key: str,
) -> tuple[Conversation, User] | None:
    row = db.execute(
        select(Conversation, User)
        .join(
            ConversationMember,
            ConversationMember.conversation_id == Conversation.id,
        )
        .join(User, User.id == ConversationMember.user_id)
        .where(
            Conversation.direct_key == direct_key,
            User.id == other_user_id,
            ConversationMember.user_id != current_user_id,
        )
    ).first()

    if row is None:
        return None

    return row[0], row[1]


def create_or_get_direct_conversation(
    db: Session,
    current_user: User,
    other_user_id: int,
) -> tuple[Conversation, User]:
    if current_user.id == other_user_id:
        raise CannotMessageSelf

    other_user = db.scalar(
        select(User).where(
            User.id == other_user_id,
            User.is_active.is_(True),
        )
    )
    if other_user is None:
        raise UserNotFound

    direct_key = _direct_key(current_user.id, other_user.id)
    existing = _find_direct_conversation(
        db,
        current_user.id,
        other_user.id,
        direct_key,
    )
    if existing is not None:
        logger.info(
            "Existing direct conversation returned. Conversation ID: %s",
            existing[0].id,
        )
        return existing

    conversation = Conversation(
        conversation_type="direct",
        direct_key=direct_key,
    )
    db.add(conversation)

    try:
        db.flush()
        db.add_all(
            [
                ConversationMember(
                    conversation_id=conversation.id,
                    user_id=current_user.id,
                ),
                ConversationMember(
                    conversation_id=conversation.id,
                    user_id=other_user.id,
                ),
            ]
        )
        db.commit()
        db.refresh(conversation)
    except IntegrityError:
        db.rollback()
        existing = _find_direct_conversation(
            db,
            current_user.id,
            other_user.id,
            direct_key,
        )
        if existing is not None:
            logger.info(
                "Concurrent direct conversation creation reused. "
                "Conversation ID: %s",
                existing[0].id,
            )
            return existing
        logger.exception("Integrity error while creating direct conversation")
        raise
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error while creating direct conversation")
        raise

    logger.info(
        "Direct conversation created. Conversation ID: %s",
        conversation.id,
    )
    return conversation, other_user


def list_direct_conversations(
    db: Session,
    current_user_id: int,
) -> list[tuple[Conversation, User]]:
    rows = db.execute(
        select(Conversation, User)
        .join(
            ConversationMember,
            ConversationMember.conversation_id == Conversation.id,
        )
        .join(User, User.id == ConversationMember.user_id)
        .where(
            Conversation.conversation_type == "direct",
            ConversationMember.user_id != current_user_id,
            Conversation.id.in_(
                select(ConversationMember.conversation_id).where(
                    ConversationMember.user_id == current_user_id
                )
            ),
            User.is_active.is_(True),
        )
        .order_by(Conversation.created_at.desc(), Conversation.id.desc())
    ).all()

    return [(row[0], row[1]) for row in rows]


def get_direct_conversation(
    db: Session,
    current_user_id: int,
    conversation_id: int,
) -> tuple[Conversation, User]:
    row = db.execute(
        select(Conversation, User)
        .join(
            ConversationMember,
            ConversationMember.conversation_id == Conversation.id,
        )
        .join(User, User.id == ConversationMember.user_id)
        .where(
            Conversation.id == conversation_id,
            Conversation.conversation_type == "direct",
            ConversationMember.user_id != current_user_id,
            Conversation.id.in_(
                select(ConversationMember.conversation_id).where(
                    ConversationMember.user_id == current_user_id
                )
            ),
        )
    ).first()

    if row is None:
        raise ConversationNotFound

    return row[0], row[1]
