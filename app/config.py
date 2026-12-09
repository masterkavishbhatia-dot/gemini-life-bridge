"""Application configuration loaded from environment variables."""

from functools import lru_cache
import os
from pydantic import BaseModel


class Settings(BaseModel):
    """Runtime settings for Gemini Life Bridge."""

    app_name: str = "Gemini Life Bridge — Civic Crisis & Disaster Triage"
    app_env: str = os.getenv("APP_ENV", "development")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    port: int = int(os.getenv("PORT", "8080"))
    # Keep the combined multipart request below Vercel's default 4.5 MB limit.
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "2"))
    max_text_chars: int = int(os.getenv("MAX_TEXT_CHARS", "12000"))
    # The README and UI promise a usable demo when no API key is configured.
    allow_demo_fallback: bool = os.getenv("ALLOW_DEMO_FALLBACK", "true").lower() in {
        "1",
        "true",
        "yes",
    }

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings (call get_settings.cache_clear() in tests)."""
    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
        port=int(os.getenv("PORT", "8080")),
        max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", "2")),
        max_text_chars=int(os.getenv("MAX_TEXT_CHARS", "12000")),
        allow_demo_fallback=os.getenv("ALLOW_DEMO_FALLBACK", "true").lower()
        in {"1", "true", "yes"},
    )
