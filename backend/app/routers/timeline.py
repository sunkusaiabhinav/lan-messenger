import logging
from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.timeline_event import TimelineEvent
from app.models.user import User
from app.schemas.timeline_event import (
    TimelineEventCreate,
    TimelineEventListResponse,
    TimelineEventResponse,
)
from app.services.timeline_service import (
    InvalidEventTime,
    TimelineEventNotFound,
    create_timeline_event,
    delete_timeline_event,
    list_timeline_events,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/conversations/{conversation_id}/events",
    tags=["Conversation timeline"],
)


def _event_response(
    event: TimelineEvent,
    username: str,
) -> TimelineEventResponse:
    starts_at = event.starts_at
    reminder_at = event.reminder_at
    reminder_sent_at = event.reminder_sent_at
    created_at = event.created_at
    if starts_at.tzinfo is None:
        starts_at = starts_at.replace(tzinfo=timezone.utc)
    if reminder_at is not None and reminder_at.tzinfo is None:
        reminder_at = reminder_at.replace(tzinfo=timezone.utc)
    if reminder_sent_at is not None and reminder_sent_at.tzinfo is None:
        reminder_sent_at = reminder_sent_at.replace(tzinfo=timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return TimelineEventResponse(
        id=event.id,
        conversation_id=event.conversation_id,
        created_by_id=event.created_by_id,
        created_by_username=username,
        title=event.title,
        description=event.description,
        starts_at=starts_at,
        reminder_at=reminder_at,
        reminder_sent_at=reminder_sent_at,
        created_at=created_at,
    )


@router.get("", response_model=TimelineEventListResponse)
def get_timeline_events(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimelineEventListResponse:
    try:
        events = list_timeline_events(db, conversation_id, current_user.id)
    except TimelineEventNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to list timeline events. Conversation ID: %s, user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve timeline events",
        )

    return TimelineEventListResponse(
        events=[_event_response(event, username) for event, username in events]
    )


@router.post(
    "",
    response_model=TimelineEventResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_timeline_event(
    conversation_id: int,
    request: TimelineEventCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimelineEventResponse:
    try:
        event = create_timeline_event(
            db,
            conversation_id,
            current_user,
            request.title,
            request.description,
            request.starts_at,
            request.reminder_minutes,
        )
    except TimelineEventNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    except InvalidEventTime:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Event time must be in the future and within one year",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to create timeline event. Conversation ID: %s, "
            "user ID: %s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create timeline event",
        )

    return _event_response(event, current_user.username)


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_timeline_event(
    conversation_id: int,
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    try:
        delete_timeline_event(
            db,
            conversation_id,
            event_id,
            current_user.id,
        )
    except TimelineEventNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Timeline event not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to delete timeline event. Event ID: %s, user ID: %s",
            event_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete timeline event",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
