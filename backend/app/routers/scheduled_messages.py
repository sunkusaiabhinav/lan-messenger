import logging
from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.user import User
from app.models.scheduled_message import ScheduledMessage
from app.schemas.scheduled_message import (
    ScheduledMessageCreate,
    ScheduledMessageListResponse,
    ScheduledMessageResponse,
)
from app.services.scheduled_message_service import (
    InvalidScheduleTime,
    ScheduledMessageNotFound,
    cancel_scheduled_message,
    create_scheduled_message,
    list_scheduled_messages,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/conversations/{conversation_id}/scheduled-messages",
    tags=["Scheduled messages"],
)


def _scheduled_response(
    message: ScheduledMessage,
) -> ScheduledMessageResponse:
    scheduled_for = message.scheduled_for
    created_at = message.created_at
    if scheduled_for.tzinfo is None:
        scheduled_for = scheduled_for.replace(tzinfo=timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return ScheduledMessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        content=message.content,
        scheduled_for=scheduled_for,
        status=message.status,
        created_at=created_at,
    )


@router.get("", response_model=ScheduledMessageListResponse)
def get_scheduled_messages(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScheduledMessageListResponse:
    try:
        scheduled_messages = list_scheduled_messages(
            db,
            conversation_id,
            current_user.id,
        )
    except ScheduledMessageNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to list scheduled messages. Conversation ID: %s, "
            "user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve scheduled messages",
        )

    return ScheduledMessageListResponse(
        scheduled_messages=[
            _scheduled_response(message) for message in scheduled_messages
        ]
    )


@router.post(
    "",
    response_model=ScheduledMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def schedule_message(
    conversation_id: int,
    request: ScheduledMessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScheduledMessageResponse:
    try:
        message = create_scheduled_message(
            db,
            conversation_id,
            current_user,
            request.content,
            request.scheduled_for,
        )
        return _scheduled_response(message)
    except ScheduledMessageNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except InvalidScheduleTime:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Scheduled time must be in the future and within one year",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to schedule message. Conversation ID: %s, user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to schedule message",
        )


@router.delete(
    "/{scheduled_message_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_scheduled_message(
    conversation_id: int,
    scheduled_message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    try:
        cancel_scheduled_message(
            db,
            conversation_id,
            scheduled_message_id,
            current_user.id,
        )
    except ScheduledMessageNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scheduled message not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to cancel scheduled message. Scheduled ID: %s, "
            "user ID: %s",
            scheduled_message_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to cancel scheduled message",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
