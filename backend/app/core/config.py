from functools import lru_cache
from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_name: str = "Multimodal Document Intelligence"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./mdi_dev.db"
    storage_root: Path = Path("../storage/uploads")
    max_upload_bytes: int = 50 * 1024 * 1024
    max_pdf_pages: int = 500
    cors_origins: list[str] = ["http://localhost:5173"]
    tesseract_cmd: str | None = None
    ocr_language: str = "eng"
    ocr_dpi: int = 180
    api_access_token: str | None = None
    rate_limit_per_minute: int = 120
    upload_rate_limit_per_minute: int = 120
    clamav_host: str | None = None
    clamav_port: int = 3310
    clamav_required: bool = False

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("max_upload_bytes")
    @classmethod
    def validate_upload_limit(cls, value: int) -> int:
        if value < 1024 or value > 250 * 1024 * 1024:
            raise ValueError("MAX_UPLOAD_BYTES must be between 1 KB and 250 MB")
        return value

    @field_validator("max_pdf_pages")
    @classmethod
    def validate_page_limit(cls, value: int) -> int:
        if not 1 <= value <= 2000:
            raise ValueError("MAX_PDF_PAGES must be between 1 and 2000")
        return value

    @field_validator("ocr_dpi")
    @classmethod
    def validate_ocr_dpi(cls, value: int) -> int:
        if not 100 <= value <= 300:
            raise ValueError("OCR_DPI must be between 100 and 300")
        return value

    @field_validator("rate_limit_per_minute", "upload_rate_limit_per_minute")
    @classmethod
    def validate_rate_limits(cls, value: int) -> int:
        if not 1 <= value <= 10000:
            raise ValueError("Rate limits must be between 1 and 10000 requests per minute")
        return value

    @model_validator(mode="after")
    def validate_production_security(self):
        if self.app_env.lower() == "production":
            if not self.api_access_token or len(self.api_access_token) < 32:
                raise ValueError("Production requires API_ACCESS_TOKEN with at least 32 characters")
            if not self.clamav_required or not self.clamav_host:
                raise ValueError("Production requires CLAMAV_REQUIRED=true and CLAMAV_HOST")
            if not self.cors_origins or "*" in self.cors_origins:
                raise ValueError("Production CORS origins must be explicit")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
