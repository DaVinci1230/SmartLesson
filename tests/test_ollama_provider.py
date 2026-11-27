"""Unit tests for services/ai_provider.py's OllamaProvider + the ollama branch
of get_provider_status(). All httpx calls are mocked -- no real Ollama needed.
"""
import httpx
import pytest
from pydantic import BaseModel

import core.config as config_module
import services.ai_provider as ai_provider


class _DummySchema(BaseModel):
    value: str


@pytest.fixture(autouse=True)
def _force_ollama(monkeypatch):
    monkeypatch.setattr(config_module, "AI_PROVIDER", "ollama")
    monkeypatch.setattr(config_module, "OLLAMA_BASE_URL", "http://localhost:11434")
    monkeypatch.setattr(config_module, "OLLAMA_MODEL", "llama3.2:3b")
    monkeypatch.setattr(config_module, "OLLAMA_TIMEOUT", 120.0)
    monkeypatch.setattr(config_module, "OLLAMA_NUM_CTX", 8192)


def _response(status_code, *, json_body=None, text_body=None):
    request = httpx.Request("POST", "http://localhost:11434/api/chat")
    if json_body is not None:
        return httpx.Response(status_code, json=json_body, request=request)
    return httpx.Response(status_code, text=text_body or "", request=request)


def test_ollama_success(monkeypatch):
    def fake_post(url, **kwargs):
        assert url == "http://localhost:11434/api/chat"
        payload = kwargs["json"]
        assert payload["model"] == "llama3.2:3b"
        assert payload["stream"] is False
        assert payload["options"]["num_ctx"] == 8192
        assert payload["format"] == _DummySchema.model_json_schema()
        return _response(200, json_body={"message": {"content": '{"value": "ok"}'}})

    monkeypatch.setattr(httpx, "post", fake_post)

    result = ai_provider.generate_json("prompt", _DummySchema)
    assert result.value == "ok"


def test_ollama_retry_then_succeed(monkeypatch):
    calls = {"count": 0}

    def fake_post(url, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return _response(200, json_body={"message": {"content": "not valid json"}})
        return _response(200, json_body={"message": {"content": '{"value": "ok"}'}})

    monkeypatch.setattr(httpx, "post", fake_post)

    result = ai_provider.generate_json("prompt", _DummySchema)
    assert result.value == "ok"
    assert calls["count"] == 2


def test_ollama_connection_refused(monkeypatch):
    def fake_post(url, **kwargs):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx, "post", fake_post)

    with pytest.raises(ai_provider.AIProviderUnreachableError, match="Start Ollama"):
        ai_provider.generate_json("prompt", _DummySchema)


def test_ollama_model_not_found(monkeypatch):
    def fake_post(url, **kwargs):
        return _response(404, text_body='{"error": "model \'llama3.2:3b\' not found, try pulling it first"}')

    monkeypatch.setattr(httpx, "post", fake_post)

    with pytest.raises(ai_provider.AIModelNotFoundError, match="ollama pull llama3.2:3b"):
        ai_provider.generate_json("prompt", _DummySchema)


def test_ollama_timeout(monkeypatch):
    def fake_post(url, **kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "post", fake_post)

    with pytest.raises(ai_provider.AIProviderTimeoutError, match="took too long"):
        ai_provider.generate_json("prompt", _DummySchema)


def test_ollama_health_reachable_model_installed(monkeypatch):
    def fake_get(url, **kwargs):
        return httpx.Response(
            200,
            json={"models": [{"name": "llama3.2:3b"}, {"name": "other:latest"}]},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", fake_get)

    provider, status = ai_provider.get_provider_status()
    assert provider == "ollama"
    assert status == "reachable_model_installed"


def test_ollama_health_reachable_model_missing(monkeypatch):
    def fake_get(url, **kwargs):
        return httpx.Response(
            200, json={"models": [{"name": "other:latest"}]}, request=httpx.Request("GET", url)
        )

    monkeypatch.setattr(httpx, "get", fake_get)

    provider, status = ai_provider.get_provider_status()
    assert provider == "ollama"
    assert status == "reachable_model_missing"


def test_ollama_health_unreachable(monkeypatch):
    def fake_get(url, **kwargs):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx, "get", fake_get)

    provider, status = ai_provider.get_provider_status()
    assert provider == "ollama"
    assert status == "unreachable"
