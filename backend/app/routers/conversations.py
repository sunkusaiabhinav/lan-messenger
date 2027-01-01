import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.conversation import Conversation, ConversationMember
from app.models.message import Message
from app.models.notification import Notification
from app.models.user import User
from app.schemas.conversation import (
    ConversationListResponse,
    ConversationResponse,
    DirectConversationCreate,
    GroupConversationCreate,
    GroupMemberInvite,
    GroupMemberResponse,
    GroupMembersResponse,
)
from app.services.conversation_service import (
    CannotMessageSelf,
    ConversationNotFound,
    GroupMemberAlreadyExists,
    GroupMemberNotFound,
    GroupNeedsMember,
    GroupPermissionDenied,
    UserNotFound,
    add_group_member,
    create_or_get_direct_conversation,
    create_group_conversation,
    get_direct_conversation,
    get_group_conversation,
    leave_group_conversation,
    list_group_conversations,
    list_group_members,
    list_direct_conversations,
    remove_group_member,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/conversations",
    tags=["Conversations"],
)


def _response(
    conversation: Conversation,
    other_user: User | None = None,
    group_name: str | None = None,
    member_count: int = 0,
) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        conversation_type=conversation.conversation_type,
        other_user=(
            {
                "id": other_user.id,
                "username": other_user.username,
            }
            if other_user is not None
            else None
        ),
        created_at=conversation.created_at,
        name=group_name,
        member_count=member_count,
    )


@router.post(
    "/direct",
    response_model=ConversationResponse,
    status_code=status.HTTP_200_OK,
)
def create_direct_conversation(
    request: DirectConversationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    try:
        conversation, other_user = create_or_get_direct_conversation(
            db,
            current_user,
            request.user_id,
        )
    except CannotMessageSelf:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot start a conversation with yourself",
        )
    except UserNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to create direct conversation. Requesting user ID: %s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create conversation",
        )

    return _response(conversation, other_user)


@router.post(
    "/groups",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_group(
    request: GroupConversationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    try:
        conversation, group, member_count = create_group_conversation(
            db,
            current_user,
            request.name,
            request.user_ids,
        )
    except GroupNeedsMember:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Add at least one other user to the group",
        )
    except UserNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or more users were not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to create group conversation. User ID: %s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create group",
        )

    return _response(
        conversation,
        group_name=group.name,
        member_count=member_count,
    )


@router.get("", response_model=ConversationListResponse)
def get_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationListResponse:
    try:
        direct_conversations = list_direct_conversations(
            db,
            current_user.id,
        )
        group_conversations = list_group_conversations(
            db,
            current_user.id,
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to list conversations. User ID: %s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve conversations",
        )

    conversations = [
        _response(conversation, other_user, member_count=2)
        for conversation, other_user in direct_conversations
    ]
    conversations.extend(
        _response(
            conversation,
            group_name=group.name,
            member_count=member_count,
        )
        for conversation, group, member_count in group_conversations
    )
    if conversations:
        conversation_ids = [conversation.id for conversation in conversations]
        unread_counts = db.execute(
            select(Notification.conversation_id, func.count(Notification.id))
            .where(
                Notification.conversation_id.in_(conversation_ids),
                Notification.user_id == current_user.id,
                Notification.notification_type == "message",
                Notification.read_at.is_(None),
            )
            .group_by(Notification.conversation_id)
        ).all()
        unread_by_conversation = dict(unread_counts)
        last_activity_rows = db.execute(
            select(Message.conversation_id, func.max(Message.created_at))
            .where(Message.conversation_id.in_(conversation_ids))
            .group_by(Message.conversation_id)
        ).all()
        activity_by_conversation = dict(last_activity_rows)
        for conversation in conversations:
            conversation.unread_count = unread_by_conversation.get(
                conversation.id,
                0,
            )
            conversation.last_activity_at = activity_by_conversation.get(
                conversation.id,
                conversation.created_at,
            )
    conversations.sort(
        key=lambda item: (item.last_activity_at, item.id),
        reverse=True,
    )
    return ConversationListResponse(conversations=conversations)


@router.get(
    "/{conversation_id}/members",
    response_model=GroupMembersResponse,
)
def get_group_members(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupMembersResponse:
    try:
        group, members = list_group_members(
            db,
            current_user.id,
            conversation_id,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to list group members. Conversation ID: %s, user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve group members",
        )

    return GroupMembersResponse(
        members=[
            GroupMemberResponse(
                id=user.id,
                username=user.username,
                joined_at=member.joined_at,
                is_admin=user.id == group.created_by,
            )
            for member, user in members
        ]
    )


@router.post(
    "/{conversation_id}/members",
    response_model=GroupMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def invite_group_member(
    conversation_id: int,
    request: GroupMemberInvite,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupMemberResponse:
    try:
        group, user = add_group_member(
            db,
            conversation_id,
            current_user,
            request.user_id,
        )
        member = db.get(
            ConversationMember,
            (conversation_id, user.id),
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    except GroupPermissionDenied:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the group admin can invite members",
        )
    except GroupMemberAlreadyExists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a group member",
        )
    except UserNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to invite group member. Conversation ID: %s, "
            "user ID: %s",
            conversation_id,
            request.user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to invite group member",
        )

    if member is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve new group member",
        )
    return GroupMemberResponse(
        id=user.id,
        username=user.username,
        joined_at=member.joined_at,
        is_admin=user.id == group.created_by,
    )


@router.delete(
    "/{conversation_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_group_member_route(
    conversation_id: int,
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    try:
        remove_group_member(
            db,
            conversation_id,
            current_user,
            user_id,
        )
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    except GroupPermissionDenied:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the group admin can remove members",
        )
    except GroupMemberNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group member not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to remove group member. Conversation ID: %s, "
            "user ID: %s, actor ID: %s",
            conversation_id,
            user_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to remove group member",
        )


@router.post(
    "/{conversation_id}/leave",
    status_code=status.HTTP_204_NO_CONTENT,
)
def leave_group(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    try:
        leave_group_conversation(db, conversation_id, current_user)
    except ConversationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to leave group. Conversation ID: %s, user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to leave group",
        )


@router.get("/{conversation_id}", response_model=ConversationResponse)
def get_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    try:
        conversation, other_user = get_direct_conversation(
            db,
            current_user.id,
            conversation_id,
        )
    except ConversationNotFound:
        try:
            conversation, group, member_count = get_group_conversation(
                db,
                current_user.id,
                conversation_id,
            )
        except ConversationNotFound:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found",
            )
        except SQLAlchemyError:
            logger.exception(
                "Failed to retrieve group conversation. User ID: %s, "
                "conversation ID: %s",
                current_user.id,
                conversation_id,
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to retrieve conversation",
            )
        return _response(
            conversation,
            group_name=group.name,
            member_count=member_count,
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to retrieve conversation. User ID: %s, conversation ID: %s",
            current_user.id,
            conversation_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve conversation",
        )

    return _response(conversation, other_user)
