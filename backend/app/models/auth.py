from typing import Literal

from pydantic import BaseModel, Field, field_validator

UI_LANGUAGES = ("tr", "en")  # the app's own languages (menus, buttons); frontend: src/i18n/languages.ts
UiLanguage = Literal[UI_LANGUAGES]  # never the buyer's language: that comes from the target market


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)
    kvkk_consent: bool

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v.strip("@") or " " in v:
            raise ValueError("invalid email")
        return v

    @field_validator("password")
    @classmethod
    def _pw_bytes(cls, v: str) -> str:
        if len(v.encode()) > 72:
            raise ValueError("password_too_long")
        return v

    @field_validator("kvkk_consent")
    @classmethod
    def _consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("KVKK consent required")
        return v


class LoginIn(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()


class LanguageIn(BaseModel):
    ui_language: UiLanguage
