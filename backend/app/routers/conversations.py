import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.conversation import Conversation
from app.models.user import User
from app.schemas.conversation import (
    ConversationListResponse,
    ConversationResponse,
    DirectConversationCreate,
)
from app.services.conversation_service import (
    CannotMessageSelf,
    ConversationNotFound,
    UserNotFound,
    create_or_get_direct_conversation,
    get_direct_conversation,
    list_direct_conversations,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/conversations",
    tags=["Conversations"],
)


def _response(
    conversation: Conversation,
    other_user: User,
) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        conversation_type=conversation.conversation_type,
        other_user={
            "id": other_user.id,
            "username": other_user.username,
        },
        created_at=conversation.created_at,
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


@router.get("", response_model=ConversationListResponse)
def get_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationListResponse:
    try:
        conversations = list_direct_conversations(db, current_user.id)
    except SQLAlchemyError:
        logger.exception(
            "Failed to list conversations. User ID: %s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve conversations",
        )

    return ConversationListResponse(
        conversations=[
            _response(conversation, other_user)
            for conversation, other_user in conversations
        ]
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
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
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
