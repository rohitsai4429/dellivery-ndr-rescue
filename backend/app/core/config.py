from pathlib import Path
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    app_name: str = "Dellivery NDR Rescue"
    app_env: str = "development"
    debug: bool = False
    tms_mock_url: str = "http://127.0.0.1:8001"

    database_url: str

    google_api_key: str = ""
    llm_model: str = "gemini-2.5-flash"

    tms_base_url: str
    tms_api_key: str = ""
    tms_use_mock: bool = True
    tms_rate_limit: int = 30
    tms_max_retries: int = 3
    tms_timeout_seconds: int = 15

    supported_languages: str = "en,hi,hinglish,ta"
    reminder_interval_minutes: int = 30

    enable_eval_endpoints: bool = False

    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()