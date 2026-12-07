import pytest

from app.config import get_settings


@pytest.fixture(autouse=True)
def _isolate_llm_env(monkeypatch):
    """Ensure pytest runs deterministically without hitting live Gemini, OpenAI, or local Ollama endpoints."""
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("OPENAI_BASE_URL", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
