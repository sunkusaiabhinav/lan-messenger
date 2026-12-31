import hashlib
import secrets
import smtplib
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.models.password_reset_token import PasswordResetToken
from app.models.user import User
from app.services.email_service import send_password_reset_email


def request_password_reset(db: Session, email: str) -> bool:
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active:
        return False

    now = datetime.now(timezone.utc)
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    reset_record = PasswordResetToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=now + timedelta(
            minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
        ),
    )
    db.add(reset_record)
    db.commit()

    try:
        send_password_reset_email(user.email, raw_token)
    except (OSError, RuntimeError, smtplib.SMTPException):
        reset_record.used_at = datetime.now(timezone.utc)
        db.commit()
        raise
    return True


def reset_password(db: Session, raw_token: str, new_password: str) -> int | None:
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)

    reset_token = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash)
        .with_for_update()
    )
    if reset_token is None:
        return None

    consumed = db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.id == reset_token.id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if consumed.rowcount != 1:
        db.rollback()
        return None

    user = db.scalar(
        select(User).where(User.id == reset_token.user_id).with_for_update()
    )
    if user is None or not user.is_active:
        db.rollback()
        return None

    user.hashed_password = hash_password(new_password)
    user.session_version += 1
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.id != reset_token.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    db.commit()
    return user.id
