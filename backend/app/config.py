"""Application settings, loaded from the project-root `.env` (no secrets required)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# project root = .../yomi  (config.py is at backend/app/config.py)
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration. Every field has a safe local default."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server
    host: str = "127.0.0.1"
    port: int = 8000

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    ollama_fallback_model: str = "gemma2:9b"
    ollama_timeout: int = 300
    ollama_temperature: float = 0.2

    # OCR — comma-separated BCP-47 hints
    ocr_languages: str = "ja-JP,en-US,es-ES"

    # CORS
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def ocr_language_list(self) -> list[str]:
        return [s.strip() for s in self.ocr_languages.split(",") if s.strip()]

    @property
    def allowed_origin_list(self) -> list[str]:
        return [s.strip() for s in self.allowed_origins.split(",") if s.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
