import logging

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.conversation import (
    Conversation,
    ConversationMember,
    GroupConversation,
)
from app.models.notification import Notification
from app.models.user import User


logger = logging.getLogger(__name__)


class UserNotFound(Exception):
    pass


class CannotMessageSelf(Exception):
    pass


class ConversationNotFound(Exception):
    pass


class GroupPermissionDenied(Exception):
    pass


class GroupMemberAlreadyExists(Exception):
    pass


class GroupMemberNotFound(Exception):
    pass


class GroupNeedsMember(Exception):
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


def create_group_conversation(
    db: Session,
    current_user: User,
    name: str,
    invited_user_ids: list[int],
) -> tuple[Conversation, GroupConversation, int]:
    user_ids = set(invited_user_ids)
    if not any(user_id != current_user.id for user_id in user_ids):
        raise GroupNeedsMember
    user_ids.add(current_user.id)
    active_user_ids = set(
        db.scalars(
            select(User.id).where(
                User.id.in_(user_ids),
                User.is_active.is_(True),
            )
        ).all()
    )
    if active_user_ids != user_ids:
        raise UserNotFound

    conversation = Conversation(conversation_type="group")
    db.add(conversation)
    try:
        db.flush()
        group = GroupConversation(
            conversation_id=conversation.id,
            name=name.strip(),
            created_by=current_user.id,
        )
        db.add(group)
        db.add_all(
            [
                ConversationMember(
                    conversation_id=conversation.id,
                    user_id=user_id,
                )
                for user_id in user_ids
            ]
        )
        db.add_all(
            [
                Notification(
                    user_id=user_id,
                    conversation_id=conversation.id,
                    actor_id=current_user.id,
                    notification_type="group_invite",
                    summary=f"{current_user.username} added you to {name.strip()}",
                )
                for user_id in user_ids
                if user_id != current_user.id
            ]
        )
        db.commit()
        db.refresh(conversation)
        db.refresh(group)
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while creating group conversation. "
            "User ID: %s",
            current_user.id,
        )
        raise

    logger.info(
        "Group conversation created. Conversation ID: %s, creator ID: %s",
        conversation.id,
        current_user.id,
    )
    return conversation, group, len(user_ids)


def list_group_conversations(
    db: Session,
    user_id: int,
) -> list[tuple[Conversation, GroupConversation, int]]:
    member_count = (
        select(func.count(ConversationMember.user_id))
        .where(
            ConversationMember.conversation_id == Conversation.id,
        )
        .correlate(Conversation)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Conversation, GroupConversation, member_count)
        .join(
            GroupConversation,
            GroupConversation.conversation_id == Conversation.id,
        )
        .join(
            ConversationMember,
            ConversationMember.conversation_id == Conversation.id,
        )
        .where(
            Conversation.conversation_type == "group",
            ConversationMember.user_id == user_id,
        )
        .order_by(Conversation.created_at.desc(), Conversation.id.desc())
    ).all()

    return [(row[0], row[1], row[2]) for row in rows]


def get_group_conversation(
    db: Session,
    user_id: int,
    conversation_id: int,
) -> tuple[Conversation, GroupConversation, int]:
    row = db.execute(
        select(Conversation, GroupConversation)
        .join(
            GroupConversation,
            GroupConversation.conversation_id == Conversation.id,
        )
        .join(
            ConversationMember,
            ConversationMember.conversation_id == Conversation.id,
        )
        .where(
            Conversation.id == conversation_id,
            Conversation.conversation_type == "group",
            ConversationMember.user_id == user_id,
        )
    ).first()
    if row is None:
        raise ConversationNotFound

    member_count = len(
        db.scalars(
            select(ConversationMember.user_id).where(
                ConversationMember.conversation_id == conversation_id
            )
        ).all()
    )
    return row[0], row[1], member_count


def list_group_members(
    db: Session,
    user_id: int,
    conversation_id: int,
) -> tuple[GroupConversation, list[tuple[ConversationMember, User]]]:
    _, group, _ = get_group_conversation(db, user_id, conversation_id)
    rows = db.execute(
        select(ConversationMember, User)
        .join(User, User.id == ConversationMember.user_id)
        .where(ConversationMember.conversation_id == conversation_id)
        .order_by(ConversationMember.joined_at, User.id)
    ).all()
    return group, [(row[0], row[1]) for row in rows]


def add_group_member(
    db: Session,
    conversation_id: int,
    current_user: User,
    user_id: int,
) -> tuple[GroupConversation, User]:
    group = db.get(GroupConversation, conversation_id)
    if group is None:
        raise ConversationNotFound
    if group.created_by != current_user.id:
        raise GroupPermissionDenied

    user = db.scalar(
        select(User).where(
            User.id == user_id,
            User.is_active.is_(True),
        )
    )
    if user is None:
        raise UserNotFound
    if db.get(ConversationMember, (conversation_id, user_id)) is not None:
        raise GroupMemberAlreadyExists

    db.add(
        ConversationMember(
            conversation_id=conversation_id,
            user_id=user_id,
        )
    )
    db.add(
        Notification(
            user_id=user_id,
            conversation_id=conversation_id,
            actor_id=current_user.id,
            notification_type="group_invite",
            summary=f"{current_user.username} added you to {group.name}",
        )
    )
    try:
        db.commit()
        db.refresh(user)
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while adding group member. Conversation ID: %s, "
            "inviter ID: %s, user ID: %s",
            conversation_id,
            current_user.id,
            user_id,
        )
        raise

    logger.info(
        "Group member added. Conversation ID: %s, inviter ID: %s, "
        "user ID: %s",
        conversation_id,
        current_user.id,
        user_id,
    )
    return group, user


def remove_group_member(
    db: Session,
    conversation_id: int,
    current_user: User,
    user_id: int,
) -> None:
    group = db.get(GroupConversation, conversation_id)
    if group is None:
        raise ConversationNotFound
    if group.created_by != current_user.id or user_id == group.created_by:
        raise GroupPermissionDenied

    member = db.get(ConversationMember, (conversation_id, user_id))
    if member is None:
        raise GroupMemberNotFound
    db.delete(member)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while removing group member. Conversation ID: %s, "
            "admin ID: %s, user ID: %s",
            conversation_id,
            current_user.id,
            user_id,
        )
        raise


def leave_group_conversation(
    db: Session,
    conversation_id: int,
    current_user: User,
) -> None:
    group = db.get(GroupConversation, conversation_id)
    member = db.get(ConversationMember, (conversation_id, current_user.id))
    if group is None or member is None:
        raise ConversationNotFound

    if group.created_by == current_user.id:
        successor = db.scalar(
            select(ConversationMember.user_id)
            .where(
                ConversationMember.conversation_id == conversation_id,
                ConversationMember.user_id != current_user.id,
            )
            .order_by(ConversationMember.joined_at, ConversationMember.user_id)
            .limit(1)
        )
        if successor is None:
            conversation = db.get(Conversation, conversation_id)
            db.delete(conversation)
            try:
                db.commit()
            except SQLAlchemyError:
                db.rollback()
                logger.exception(
                    "Database error while deleting empty group. "
                    "Conversation ID: %s, user ID: %s",
                    conversation_id,
                    current_user.id,
                )
                raise
            return
        group.created_by = successor

    db.delete(member)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while leaving group. Conversation ID: %s, "
            "user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise

    logger.info(
        "User left group. Conversation ID: %s, user ID: %s",
        conversation_id,
        current_user.id,
    )
