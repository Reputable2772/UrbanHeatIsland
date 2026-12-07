from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT_DIR / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE) if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = f"sqlite:///{(ROOT_DIR / 'backend' / 'urbanheat.db').as_posix()}"

    # Google Gemini API (Primary AI Engine)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # Optional OpenAI / OpenAI-compatible fallback (e.g., Ollama at http://localhost:11434/v1)
    openai_api_key: str = ""
    openai_base_url: str = ""
    openai_model: str = "gpt-4o-mini"

    # Satellite credentials
    nasa_earthdata_token: str = ""
    usgs_eros_username: str = ""
    usgs_eros_token: str = ""
    copernicus_client_id: str = ""
    copernicus_client_secret: str = ""
    gee_service_account: str = ""
    gee_private_key_path: str = ""

    # Server & CORS
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Classification thresholds (Celsius LST)
    hotspot_moderate_threshold: float = 34.0
    hotspot_high_threshold: float = 38.0
    hotspot_extreme_threshold: float = 42.0

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def openai_configured(self) -> bool:
        return bool(self.openai_api_key.strip() or self.openai_base_url.strip())

    @property
    def llm_configured(self) -> bool:
        return self.gemini_configured or self.openai_configured

    @property
    def active_llm_model(self) -> str:
        if self.gemini_configured:
            return self.gemini_model.strip() or "gemini-3.5-flash-lite"
        return self.openai_model

    @property
    def is_ollama(self) -> bool:
        url = self.openai_base_url.strip().lower()
        return "11434" in url or "ollama" in url

    @property
    def llm_provider_label(self) -> str:
        if self.gemini_configured:
            return "Google Gemini"
        if self.is_ollama:
            return "Ollama (Local LLM)"
        if self.openai_base_url.strip():
            return "OpenAI-Compatible API"
        return "OpenAI API"

    @property
    def nasa_modis_configured(self) -> bool:
        return bool(self.nasa_earthdata_token and self.nasa_earthdata_token.strip())

    @property
    def usgs_landsat_configured(self) -> bool:
        return bool(self.usgs_eros_username.strip() and self.usgs_eros_token.strip())

    @property
    def sentinel2_configured(self) -> bool:
        return bool(self.copernicus_client_id.strip() and self.copernicus_client_secret.strip())

    @property
    def gee_configured(self) -> bool:
        return bool(
            self.gee_service_account.strip()
            and self.gee_private_key_path.strip()
            and Path(self.gee_private_key_path).exists()
        )


@lru_cache
def _load_settings(_env_mtime_ns: int) -> Settings:
    return Settings()


def get_settings() -> Settings:
    mtime_ns = ENV_FILE.stat().st_mtime_ns if ENV_FILE.exists() else 0
    return _load_settings(mtime_ns)


get_settings.cache_clear = _load_settings.cache_clear  # type: ignore[attr-defined]
