import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    app_name: str = "Dellivery NDR Rescue"
    app_env: str = "development"
    app_version: str = "1.0.0"
    debug: bool = False
    tms_mock_url: str = "http://127.0.0.1:8001"

    database_url: str
    database_url_unpooled: str = ""

    google_api_key: str = ""
    google_client_id: str = ""
    otp_hmac_secret: SecretStr = SecretStr("")
    otp_email_provider: Literal["smtp", "brevo"] = "smtp"
    brevo_api_key: SecretStr = SecretStr("")
    brevo_sender_email: str = ""
    brevo_sender_name: str = "Dellivery NDR Rescue AI"
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from_email: str = ""
    smtp_from_name: str = "Dellivery NDR Rescue AI"
    smtp_use_tls: bool = True
    groq_api_key: str = ""
    llm_model: str = "gemini-3.5-flash-lite"
    gemini_model: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    llm_primary_provider: str = "gemini"
    llm_fallback_provider: str = "groq"
    llm_timeout_seconds: float = 15.0
    llm_max_retries: int = 2
    llm_max_output_tokens: int = Field(default=512, gt=0, le=8192)
    llm_cooldown_seconds: float = 60.0
    enable_deterministic_fallback: bool = True
    enable_live_llm_in_chat: bool = True

    @property
    def effective_gemini_model(self) -> str:
        return self.gemini_model.strip() or self.llm_model

    tms_base_url: str = ""
    dellivery_tms_base_url: str = ""
    tms_api_key: str = ""
    dellivery_tms_provisioning_api_key: SecretStr = SecretStr("")
    tms_provider: str = ""
    tms_use_mock: bool = True
    tms_mock_in_process: bool = False
    mock_tms_synthetic_only: bool = False
    allow_production_mock_tms: bool = False
    tms_rate_limit: int = 30
    tms_max_retries: int = 3
    tms_timeout_seconds: float = Field(default=15.0, gt=0)
    tms_webhook_public_base_url: str = ""

    supported_languages: str = "en,hi,hinglish,ta"
    reminder_interval_minutes: int = 30
    reminder_poll_seconds: int = 5
    enable_startup_recovery: bool = False
    enable_reminder_scheduler: bool = False

    enable_eval_endpoints: bool = False
    enable_demo_mode: bool = True
    demo_tms_api_key: str = ""
    demo_admin_key: SecretStr = SecretStr("")

    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    session_secret: str = ""
    session_ttl_hours: int = 12
    session_cookie_secure: bool = False

    operations_tenant_keys: dict[str, str] = {}
    evaluation_credential_encryption_key: str = ""
    evaluation_credential_encryption_keys: list[str] = []
    tenant_fingerprint_key: str = ""

    # Configurable cost assumptions (INR) for analytics
    cost_rto_low_inr: float = 150.0
    cost_rto_high_inr: float = 200.0
    cost_llm_input_per_1m_inr: float = 8.5
    cost_llm_output_per_1m_inr: float = 34.0
    cost_groq_input_per_1m_inr: float = 13.0
    cost_groq_output_per_1m_inr: float = 51.0
    cost_whatsapp_message_inr: float = 0.85
    cost_voice_call_inr: float = 2.5

    # Voice adapter (Bonus)
    voice_provider: str = "simulated"

    @property
    def migration_database_url(self) -> str:
        return self.database_url_unpooled or self.database_url

    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("operations_tenant_keys")
    @classmethod
    def validate_operations_tenant_keys(cls, values: dict[str, str]) -> dict[str, str]:
        if any(
            not re.fullmatch(r"[a-f0-9]{64}", tenant_id)
            or len(key) < 32
            or not key.isascii()
            for tenant_id, key in values.items()
        ):
            raise ValueError(
                "Operations tenant IDs must be fingerprints and keys must be "
                "at least 32 ASCII characters"
            )
        if len(set(values.values())) != len(values):
            raise ValueError("Operations keys must be unique per tenant")
        return values

    @model_validator(mode="after")
    def validate_demo_admin_key(self) -> "Settings":
        key = self.demo_admin_key.get_secret_value()
        if not key:
            return self
        if len(key) < 32 or not key.isascii() or key != key.strip():
            raise ValueError(
                "Demo admin key must be at least 32 ASCII characters without "
                "leading or trailing whitespace"
            )
        configured_credentials = {
            self.demo_tms_api_key.strip(),
            self.tms_api_key.strip(),
            self.session_secret.strip(),
            self.tenant_fingerprint_key.strip(),
            self.evaluation_credential_encryption_key.strip(),
            self.otp_hmac_secret.get_secret_value().strip(),
            *(value.strip() for value in self.evaluation_credential_encryption_keys),
            *(value.strip() for value in self.operations_tenant_keys.values()),
        }
        if key in configured_credentials:
            raise ValueError(
                "Demo admin key must be unique from other configured credentials"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
