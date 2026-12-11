"""Authentication schemas: register / login / token / current user.

Passwords are write-only here: they are accepted on register/login and
hashed on the backend (bcrypt, services/auth_service.py); no response
schema contains a password or password hash.
"""

import re

from pydantic import BaseModel, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(value):
    if isinstance(value, str):
        return value.strip().lower()
    return value


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name", mode="before")
    @classmethod
    def _trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("email", mode="before")
    @classmethod
    def _normalize(cls, value):
        return _normalize_email(value)

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value):
        if not EMAIL_RE.match(value):
            raise ValueError("Enter a valid email address (name@example.com).")
        return value


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def _normalize(cls, value):
        return _normalize_email(value)


class AuthUserResponse(BaseModel):
    user_id: str
    name: str
    email: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: AuthUserResponse
