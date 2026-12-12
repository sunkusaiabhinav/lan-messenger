import unittest

from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import verify_password
from app.database import Base
from app.models.account_security import AccountSecurity
from app.models.user import User
from app.models.user_profile import UserProfile
from app.schemas.user import UserCreate
from app.services.auth_service import login_user, register_user


class RegistrationSecurityTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        self.db = self.session_factory()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    @staticmethod
    def registration_data(**overrides: str) -> UserCreate:
        values = {
            "first_name": "Ada",
            "last_name": "Lovelace",
            "username": "ada",
            "email": "ada@example.com",
            "password": "SecurePass123!",
            "security_question": "first_pet",
            "security_answer": "  MIMI   Cat ",
        }
        values.update(overrides)
        return UserCreate(**values)

    def test_registration_saves_profile_and_hashed_security_answer(self):
        user = register_user(self.db, self.registration_data())
        profile = self.db.get(UserProfile, user.id)
        account_security = self.db.get(AccountSecurity, user.id)

        self.assertEqual(profile.first_name, "Ada")
        self.assertEqual(profile.last_name, "Lovelace")
        self.assertEqual(account_security.security_question, "first_pet")
        self.assertNotEqual(account_security.security_answer_hash, "mimi cat")
        self.assertTrue(
            verify_password(
                "mimi cat",
                account_security.security_answer_hash,
            )
        )
        self.assertFalse(
            verify_password(
                "different answer",
                account_security.security_answer_hash,
            )
        )

    def test_registration_rejects_password_missing_a_complexity_rule(self):
        with self.assertRaises(ValidationError):
            self.registration_data(password="Lowercase123")

        with self.assertRaises(ValidationError):
            self.registration_data(password="NoSpecial123")

        with self.assertRaises(ValidationError):
            self.registration_data(password="Short1!")

    def test_registration_rejects_unknown_question_and_blank_answer(self):
        with self.assertRaises(ValidationError):
            self.registration_data(security_question="mother_maiden")

        with self.assertRaises(ValidationError):
            self.registration_data(security_answer="   ")

    def test_login_still_uses_password_and_account_commits_atomically(self):
        user = register_user(self.db, self.registration_data())
        result = login_user(self.db, user.email, "SecurePass123!")

        self.assertIsNotNone(result)
        self.assertIsNotNone(self.db.get(AccountSecurity, user.id))
        self.assertIsNotNone(self.db.get(UserProfile, user.id))


if __name__ == "__main__":
    unittest.main()
