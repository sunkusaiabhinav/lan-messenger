
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.user import (
    UserCreate,
    UserResponse,
    LoginRequest,
    TokenResponse
)
from app.services.auth_service import (
    register_user,
    login_user,
    EmailAlreadyRegistered
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"]
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def register(
    user_data: UserCreate,
    db: Session = Depends(get_db)
):
    logger.info("Registration API request received")

    try:
        new_user = register_user(db, user_data)

        logger.info(
            "Registration API completed successfully. User ID: %s",
            new_user.id
        )

        return new_user

    except EmailAlreadyRegistered:
        logger.warning("Registration API rejected: duplicate email")

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered"
        )


@router.post(
    "/login",
    response_model=TokenResponse
)
def login(
    login_data: LoginRequest,
    db: Session = Depends(get_db)
):
    logger.info("Login API request received")

    token = login_user(
        db,
        login_data.email,
        login_data.password
    )

    if not token:
        logger.warning("Login API failed: invalid credentials")

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    logger.info("Login API completed successfully")

    return token


@router.get(
    "/me",
    response_model=UserResponse
)
def get_me(current_user: User = Depends(get_current_user)):
    logger.info(
        "Current user profile API completed successfully. User ID: %s",
        current_user.id
    )

    return current_user
