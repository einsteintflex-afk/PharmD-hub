import re
from pydantic import BaseModel, EmailStr, Field, field_validator
from .security import validate_password

_TAG = re.compile(r"<[^>]*>")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def clean(s: str) -> str:
    """Strip HTML tags and control chars from free text (UI also escapes on render)."""
    return _CTRL.sub("", _TAG.sub("", s)).strip()


class RegisterIn(BaseModel):
    email: EmailStr
    password: str
    full_name: str = Field(min_length=2, max_length=200)
    university: str | None = Field(default=None, max_length=200)

    @field_validator("password")
    @classmethod
    def _pw(cls, v):
        validate_password(v)
        return v

    @field_validator("full_name", "university")
    @classmethod
    def _clean(cls, v):
        return clean(v) if v else v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class EmailIn(BaseModel):
    email: EmailStr


class TokenIn(BaseModel):
    token: str = Field(max_length=200)


class ResetIn(TokenIn):
    password: str

    @field_validator("password")
    @classmethod
    def _pw(cls, v):
        validate_password(v)
        return v


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _pw(cls, v):
        validate_password(v)
        return v


class ProfileIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    university: str | None = Field(default=None, max_length=200)


class AcceptInviteIn(ResetIn):
    full_name: str = Field(min_length=2, max_length=200)
