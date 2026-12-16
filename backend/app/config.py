from pathlib import Path

from pydantic import PositiveFloat, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_solver_model: str | None = None
    llm_timeout_seconds: PositiveFloat = 60.0
    cors_origin_regex: str = (
        r"chrome-extension://[a-z0-9-]+|http://(?:localhost|127\.0\.0\.1)(?::\d+)?"
    )
