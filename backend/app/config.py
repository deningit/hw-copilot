from pathlib import Path

from pydantic import PositiveFloat, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    gdz_cache_dir: Path = Path(__file__).resolve().parents[1] / ".cache" / "gdz"
    gdz_cache_days: int = 7
    gdz_timeout_seconds: PositiveFloat = 20
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_solver_model: str | None = None
    llm_vision_model: str | None = None
    attachment_max_files: int = 5
    attachment_max_bytes: int = 10 * 1024 * 1024
    attachment_max_pages: int = 5
    attachment_max_page_pixels: int = 16_000_000
    attachment_max_docx_unpacked_bytes: int = 64 * 1024 * 1024
    llm_timeout_seconds: PositiveFloat = 60.0
    cors_origin_regex: str = (
        r"chrome-extension://[a-z0-9-]+|http://(?:localhost|127\.0\.0\.1)(?::\d+)?"
    )
