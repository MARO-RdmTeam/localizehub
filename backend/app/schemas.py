from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

LANG_CODE_RE = r"^[a-zA-Z]{2,3}(-[A-Za-z0-9]{2,8})*$"
LanguageCode = str


class RegisterIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenIn(BaseModel):
    token: str = Field(min_length=8, max_length=256)


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=8, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ProfileUpdateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class ProjectCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    source_language: LanguageCode = Field(default="en", pattern=LANG_CODE_RE)
    target_languages: list[LanguageCode] = Field(default_factory=list, max_length=60)

    @field_validator("target_languages")
    @classmethod
    def _valid_codes(cls, v: list[str]) -> list[str]:
        import re

        for code in v:
            if not re.match(LANG_CODE_RE, code):
                raise ValueError(f"Invalid language code: {code}")
        return v


class ProjectUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class LanguageCreateIn(BaseModel):
    code: LanguageCode = Field(pattern=LANG_CODE_RE)
    is_source: bool = False
    tone: str = Field(default="neutral", max_length=40)
    formality: str = Field(default="neutral", max_length=40)
    style: str = Field(default="", max_length=2000)
    context_notes: str = Field(default="", max_length=5000)


class LanguageUpdateIn(BaseModel):
    tone: str | None = Field(default=None, max_length=40)
    formality: str | None = Field(default=None, max_length=40)
    style: str | None = Field(default=None, max_length=2000)
    context_notes: str | None = Field(default=None, max_length=5000)


TranslationStatus = Literal["untranslated", "ai_draft", "in_review", "approved", "needs_changes"]


class TranslationUpdateIn(BaseModel):
    language_code: LanguageCode = Field(pattern=LANG_CODE_RE)
    text: str | None = Field(default=None, max_length=50000)
    status: TranslationStatus | None = None


class BulkActionIn(BaseModel):
    string_ids: list[str] = Field(min_length=1, max_length=2000)
    language_code: LanguageCode = Field(pattern=LANG_CODE_RE)
    action: Literal["approve", "needs_changes", "in_review", "untranslated"]


class GlossaryCreateIn(BaseModel):
    source_term: str = Field(min_length=1, max_length=300)
    target_term: str = Field(min_length=1, max_length=300)
    target_language: LanguageCode = Field(pattern=LANG_CODE_RE)
    source_language: LanguageCode | None = Field(default=None, pattern=LANG_CODE_RE)
    description: str = Field(default="", max_length=5000)
    context: str = Field(default="", max_length=5000)
    category: str = Field(default="general", max_length=60)
    notes: str = Field(default="", max_length=5000)
    locked: bool = False


class GlossaryUpdateIn(BaseModel):
    source_term: str | None = Field(default=None, min_length=1, max_length=300)
    target_term: str | None = Field(default=None, min_length=1, max_length=300)
    target_language: LanguageCode | None = Field(default=None, pattern=LANG_CODE_RE)
    description: str | None = Field(default=None, max_length=5000)
    context: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=5000)
    locked: bool | None = None


class QARequestIn(BaseModel):
    language_code: LanguageCode | None = Field(default=None, pattern=LANG_CODE_RE)


class TranslateIn(BaseModel):
    language_code: LanguageCode = Field(pattern=LANG_CODE_RE)
    scope: Literal["selected", "file", "project", "untranslated"] = "selected"
    string_ids: list[str] = Field(default_factory=list, max_length=5000)
    file_id: str | None = None
    overwrite: bool = False
    provider_id: str | None = None


class SuggestIn(BaseModel):
    string_id: str
    language_code: LanguageCode = Field(pattern=LANG_CODE_RE)
    provider_id: str | None = None


ProviderType = Literal["openai_compatible", "libretranslate", "google_cloud"]


class AIProviderCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    provider_type: ProviderType
    base_url: str = Field(default="", max_length=400)
    model: str = Field(default="", max_length=120)
    api_key: str | None = Field(default=None, max_length=500)
    is_default: bool = False


class AIProviderUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    provider_type: ProviderType | None = None
    base_url: str | None = Field(default=None, max_length=400)
    model: str | None = Field(default=None, max_length=120)
    api_key: str | None = Field(default=None, max_length=500)
    is_default: bool | None = None


class InviteCreateIn(BaseModel):
    email: EmailStr
    role: Literal["admin", "translator", "reviewer"] = "translator"


class MemberRoleIn(BaseModel):
    role: Literal["admin", "translator", "reviewer"]


class WorkspaceUpdateIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class ExportRequestIn(BaseModel):
    languages: list[LanguageCode] = Field(default_factory=list, max_length=60)
    file_ids: list[str] = Field(default_factory=list, max_length=500)
    allow_untranslated: bool = False


class BillingCheckoutIn(BaseModel):
    plan: Literal["indie", "studio"]
