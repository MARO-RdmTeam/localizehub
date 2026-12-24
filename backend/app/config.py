from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent

# All plan limits live here and can be overridden with the PLAN_LIMITS_JSON env var.
DEFAULT_PLANS: dict = {
    "free": {
        "name": "Free",
        "price": 0,
        "max_projects": 2,
        "max_strings_per_project": 2000,
        "ai_chars_per_month": 5000,
        "max_languages": 2,
        "formats": ["json", "csv", "txt", "po", "yaml"],
        "glossary": False,
        "zip_export": False,
        "team": False,
        "advanced_qa": False,
        "max_members": 1,
    },
    "indie": {
        "name": "Indie",
        "price": 19,
        "max_projects": 15,
        "max_strings_per_project": 20000,
        "ai_chars_per_month": 250000,
        "max_languages": 10,
        "formats": ["json", "csv", "txt", "po", "yaml", "xliff", "resx", "xml"],
        "glossary": True,
        "zip_export": True,
        "team": False,
        "advanced_qa": False,
        "max_members": 1,
    },
    "studio": {
        "name": "Studio",
        "price": 79,
        "max_projects": 100,
        "max_strings_per_project": 200000,
        "ai_chars_per_month": 2000000,
        "max_languages": 50,
        "formats": ["json", "csv", "txt", "po", "yaml", "xliff", "resx", "xml"],
        "glossary": True,
        "zip_export": True,
        "team": True,
        "advanced_qa": True,
        "max_members": 25,
    },
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "LocalizeHub API"
    debug: bool = False
    database_url: str = "sqlite:///./localizehub.db"
    secret_key: str = "dev-insecure-secret-change-me"
    access_token_expire_minutes: int = 60 * 24
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:3000"

    max_upload_mb: int = 10
    max_strings_per_project: int = 50000
    rate_limit_per_minute: int = 300

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "LocalizeHub <no-reply@localizehub.app>"
    # Resend transactional email API key (re_...). Free plan: 3000 emails/month,
    # 100/day, no credit card. Uses HTTPS on port 443.
    resend_api_key: str = ""
    # SendGrid transactional email API key (SG....). Free plan: 100 emails/day,
    # no credit card. Uses HTTPS on port 443.
    sendgrid_api_key: str = ""
    # Brevo transactional email API key (xkeysib-...). Preferred on hosts that
    # block outbound SMTP ports, such as Render free web services.
    brevo_api_key: str = ""
    # Mailjet transactional email API keys (API key + secret key). Free plan:
    # 6,000 emails/month, 200/day, no credit card. Uses HTTPS on port 443.
    mailjet_api_key: str = ""
    mailjet_api_secret: str = ""

    default_plan: str = "free"
    plan_limits_json: str = ""

    stripe_secret_key: str = ""
    stripe_price_indie: str = ""
    stripe_price_studio: str = ""

    openai_api_key: str = ""

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        # Render, Neon and Heroku hand out postgres:// or postgresql:// URLs.
        # Use the psycopg2 driver that requirements.txt installs.
        if value.startswith("postgres://"):
            return "postgresql+psycopg2://" + value[len("postgres://"):]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg2://" + value[len("postgresql://"):]
        return value

    @property
    def email_provider(self) -> str:
        if self.resend_api_key:
            return "resend"
        if self.sendgrid_api_key:
            return "sendgrid"
        if self.brevo_api_key:
            return "brevo"
        if self.mailjet_api_key and self.mailjet_api_secret:
            return "mailjet"
        if self.smtp_host:
            return "smtp"
        return ""

    @property
    def email_configured(self) -> bool:
        return bool(self.email_provider)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def plans(self) -> dict:
        if self.plan_limits_json:
            try:
                return json.loads(self.plan_limits_json)
            except json.JSONDecodeError:
                pass
        return DEFAULT_PLANS

    def plan(self, key: str) -> dict:
        plans = self.plans
        return plans.get(key) or plans[DEFAULT_PLANS.get("free") and "free"]

    def plan_limits(self, key: str) -> dict:
        plans = self.plans
        merged = dict(plans.get("free", {}))
        merged.update(plans.get(key, {}))
        merged["key"] = key if key in plans else "free"
        return merged


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
