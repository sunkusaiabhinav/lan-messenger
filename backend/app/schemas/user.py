from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(min_length=1, max_length=50)
    username: str = Field(
        min_length=3,
        max_length=50
    )

    email: EmailStr

    password: str = Field(
        min_length=8,
        max_length=128
    )

    security_question: Literal[
        "first_pet",
        "first_school",
        "birth_city",
        "favorite_teacher",
    ]
    security_answer: str = Field(min_length=2, max_length=128)

    @field_validator("first_name", "last_name", "username")
    @classmethod
    def text_fields_must_not_be_blank(cls, value: str) -> str:
        normalized_value = value.strip()
        if not normalized_value:
            raise ValueError("This field cannot be blank")
        return normalized_value

    @field_validator("security_answer")
    @classmethod
    def security_answer_must_not_be_blank(cls, value: str) -> str:
        normalized_value = " ".join(value.split())
        if len(normalized_value) < 2:
            raise ValueError("Security answer must be at least 2 characters")
        return normalized_value

    @field_validator("password")
    @classmethod
    def password_must_meet_complexity_rules(cls, value: str) -> str:
        return validate_password_strength(value)


def validate_password_strength(value: str) -> str:
    requirements = {
        "an uppercase letter": re.search(r"[A-Z]", value) is not None,
        "a lowercase letter": re.search(r"[a-z]", value) is not None,
        "a number": re.search(r"[0-9]", value) is not None,
        "a special character": re.search(r"[^A-Za-z0-9]", value)
        is not None,
    }
    missing = [
        requirement
        for requirement, is_present in requirements.items()
        if not is_present
    ]
    if missing:
        raise ValueError("Password must include " + ", ".join(missing))
    return value


class UserResponse(BaseModel):
    id: int
    username: str
    email: EmailStr
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)



class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_must_meet_complexity_rules(cls, value: str) -> str:
        return validate_password_strength(value)
