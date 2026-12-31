
from datetime import datetime, timedelta, timezone

import jwt
from jwt.exceptions import InvalidTokenError

from app.core.config import settings


def create_access_token(user_id: int, session_version: int = 0) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "exp": expire,
        "ver": session_version,
    }

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )


def verify_access_token(
    token: str,
    session_version: int | None = None,
) -> int | None:
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )

        user_id = payload.get("sub")

        if user_id is None:
            return None

        token_version = payload.get("ver", 0)
        if (
            not isinstance(token_version, int)
            or isinstance(token_version, bool)
            or (
                session_version is not None
                and token_version != session_version
            )
        ):
            return None

        return int(user_id)

    except (InvalidTokenError, ValueError, TypeError):
        return None
