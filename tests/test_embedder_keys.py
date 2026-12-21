"""The embedder must read the Gemini key pool, not only GOOGLE_API_KEY."""

from config.settings import settings
from processing.embedder import Embedder, _embedding_api_key


def test_embedder_uses_pool_when_google_key_is_empty(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_keys", "pool-key-1,pool-key-2")
    monkeypatch.setattr(settings, "google_api_key", "")

    assert _embedding_api_key() == "pool-key-1"

    embedder = Embedder()
    assert embedder._api_key == "pool-key-1"


def test_embedder_falls_back_to_google_key(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_keys", "")
    monkeypatch.setattr(settings, "google_api_key", "single-key")

    assert _embedding_api_key() == "single-key"
