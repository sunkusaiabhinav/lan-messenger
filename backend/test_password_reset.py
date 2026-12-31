import hashlib
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.jwt import create_access_token, verify_access_token
from app.core.security import hash_password, verify_password
from app.database import Base
from app.models.password_reset_token import PasswordResetToken
from app.models.user import User
from app.services.password_reset_service import (
    request_password_reset,
    reset_password,
)


class PasswordResetTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        self.db = self.session_factory()
        self.user = User(
            username="ada",
            email="ada@example.com",
            hashed_password=hash_password("OldPassword123!"),
        )
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def create_reset_token(self, raw_token, expires_at):
        self.db.add(
            PasswordResetToken(
                user_id=self.user.id,
                token_hash=hashlib.sha256(
                    raw_token.encode("utf-8")
                ).hexdigest(),
                expires_at=expires_at,
            )
        )
        self.db.commit()

    def test_request_sends_one_time_token_without_persisting_plaintext(self):
        sent_tokens = []
        with patch(
            "app.services.password_reset_service.send_password_reset_email",
            side_effect=lambda _recipient, token: sent_tokens.append(token),
        ):
            request_password_reset(self.db, self.user.email)

        self.assertEqual(len(sent_tokens), 1)
        saved = self.db.query(PasswordResetToken).one()
        self.assertNotEqual(saved.token_hash, sent_tokens[0])
        self.assertEqual(
            saved.token_hash,
            hashlib.sha256(sent_tokens[0].encode("utf-8")).hexdigest(),
        )

    def test_invalid_token_is_rejected(self):
        self.assertIsNone(
            reset_password(self.db, "not-a-valid-token", "NewPassword123!")
        )

    def test_expired_token_is_rejected(self):
        self.create_reset_token(
            "expired-token",
            datetime.now(timezone.utc) - timedelta(minutes=1),
        )

        self.assertIsNone(
            reset_password(self.db, "expired-token", "NewPassword123!")
        )
        self.assertTrue(
            verify_password("OldPassword123!", self.user.hashed_password)
        )

    def test_valid_token_hashes_password_and_revokes_sessions_once(self):
        self.create_reset_token(
            "valid-token",
            datetime.now(timezone.utc) + timedelta(minutes=10),
        )
        old_access_token = create_access_token(self.user.id, self.user.session_version)

        result = reset_password(self.db, "valid-token", "NewPassword123!")

        self.assertEqual(result, self.user.id)
        self.assertNotEqual(self.user.hashed_password, "NewPassword123!")
        self.assertTrue(
            verify_password("NewPassword123!", self.user.hashed_password)
        )
        self.assertFalse(
            verify_password("OldPassword123!", self.user.hashed_password)
        )
        self.assertEqual(self.user.session_version, 1)
        self.assertIsNone(
            verify_access_token(old_access_token, self.user.session_version)
        )
        self.assertEqual(
            verify_access_token(
                create_access_token(self.user.id, self.user.session_version),
                self.user.session_version,
            ),
            self.user.id,
        )
        self.assertIsNone(
            reset_password(self.db, "valid-token", "AnotherPassword123!")
        )

    def test_request_replaces_previous_unused_token(self):
        previous_tokens = []
        with patch(
            "app.services.password_reset_service.send_password_reset_email",
            side_effect=lambda _recipient, token: previous_tokens.append(token),
        ):
            request_password_reset(self.db, self.user.email)
            request_password_reset(self.db, self.user.email)

        self.assertEqual(len(previous_tokens), 2)
        self.assertIsNone(
            reset_password(self.db, previous_tokens[0], "NewPassword123!")
        )
        self.assertEqual(
            reset_password(self.db, previous_tokens[1], "NewPassword123!"),
            self.user.id,
        )


if __name__ == "__main__":
    unittest.main()
