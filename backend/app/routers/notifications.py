import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import (
    NotificationListResponse,
    NotificationResponse,
)
from app.services.notification_service import (
    NotificationNotFound,
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/notifications",
    tags=["Notifications"],
)


def _response(notification: Notification) -> NotificationResponse:
    return NotificationResponse(
        id=notification.id,
        conversation_id=notification.conversation_id,
        notification_type=notification.notification_type,
        summary=notification.summary,
        created_at=notification.created_at,
        read_at=notification.read_at,
    )


@router.get("", response_model=NotificationListResponse)
def get_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
) -> NotificationListResponse:
    try:
        notifications, unread_count = list_user_notifications(
            db,
            current_user.id,
            limit,
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to retrieve notifications. User ID: %s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve notifications",
        )

    return NotificationListResponse(
        notifications=[_response(notification) for notification in notifications],
        unread_count=unread_count,
    )


@router.post("/{notification_id}/read", response_model=NotificationResponse)
def read_notification(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    try:
        notification = mark_notification_read(
            db,
            notification_id,
            current_user.id,
        )
    except NotificationNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )
    except SQLAlchemyError:
        logger.exception(
            "Failed to mark notification read. Notification ID: %s, "
            "user ID: %s",
            notification_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update notification",
        )
    return _response(notification)


@router.post(
    "/read-all",
    status_code=status.HTTP_204_NO_CONTENT,
)
def read_all_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    try:
        mark_all_notifications_read(db, current_user.id)
    except SQLAlchemyError:
        logger.exception(
            "Failed to mark all notifications read. User ID: %s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update notifications",
        )
