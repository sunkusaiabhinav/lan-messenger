
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.account_security import AccountSecurity
from app.models.user import User
from app.models.user_profile import UserProfile
from app.schemas.user import UserCreate
from app.core.security import hash_password, verify_password
from app.core.jwt import create_access_token
from app.core.logging_config import get_logger


logger = get_logger(__name__)


class EmailAlreadyRegistered(Exception):
    pass


def register_user(db: Session, user_data: UserCreate):

    logger.info("User registration process started")

    # 1. Check whether email already exists
    existing_user = db.scalar(
        select(User).where(User.email == user_data.email)
    )

    if existing_user:
        logger.warning("Registration rejected: email already registered")
        raise EmailAlreadyRegistered

    # 2. Hash the password
    hashed_password = hash_password(user_data.password)

    # 3. Create SQLAlchemy user object
    new_user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=hashed_password
    )
    security_answer = " ".join(
        user_data.security_answer.casefold().split()
    )
    db.add(new_user)

    try:
        db.flush()
        db.add_all(
            [
                AccountSecurity(
                    user_id=new_user.id,
                    security_question=user_data.security_question,
                    security_answer_hash=hash_password(security_answer),
                ),
                UserProfile(
                    user_id=new_user.id,
                    first_name=user_data.first_name,
                    last_name=user_data.last_name,
                ),
            ]
        )
        db.commit()
        db.refresh(new_user)

    except IntegrityError:
        db.rollback()
        logger.exception("Database integrity error during registration")
        raise EmailAlreadyRegistered

    except Exception:
        db.rollback()
        logger.exception("Unexpected error during user registration")
        raise

    # 5. Get generated database values
    db.refresh(new_user)

    logger.info(
        "User registered successfully. User ID: %s",
        new_user.id
    )

    return new_user


def login_user(db: Session, email: str, password: str):

    logger.info("Login process started")

    # 1. Find user by email
    user = db.scalar(
        select(User).where(User.email == email)
    )

    if not user:
        logger.warning("Login failed: user not found")
        return None

    if not user.is_active:
        logger.warning(
            "Login rejected: inactive user ID: %s",
            user.id
        )
        return None

    # 2. Verify password
    if not verify_password(password, user.hashed_password):
        logger.warning(
            "Login failed: invalid password for user ID: %s",
            user.id
        )
        return None

    # 3. Generate JWT
    access_token = create_access_token(user.id, user.session_version)

    logger.info(
        "Login successful. User ID: %s",
        user.id
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }
