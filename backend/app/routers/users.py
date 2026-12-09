import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.conversation import UserSearchResult


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/users",
    tags=["Users"],
)


@router.get("/search", response_model=list[UserSearchResult])
def search_users(
    q: str = Query(min_length=2, max_length=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[User]:
    normalized_query = q.strip()
    if len(normalized_query) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Search query must contain at least 2 non-space characters",
        )

    search_term = f"%{normalized_query}%"
    try:
        users = db.scalars(
            select(User)
            .where(
                User.is_active.is_(True),
                User.id != current_user.id,
                or_(
                    User.username.ilike(search_term),
                    User.email.ilike(search_term),
                ),
            )
            .order_by(User.username)
            .limit(20)
        ).all()
    except SQLAlchemyError:
        logger.exception(
            "User search database error. Requesting user ID: %s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to search users",
        )

    logger.info(
        "User search completed. Requesting user ID: %s, results: %s",
        current_user.id,
        len(users),
    )
    return list(users)
