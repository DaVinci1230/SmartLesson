"""Unit tests for services/ai_provider.py's generate_json() -- the retry-once
behavior and the "connection errors are never retried" distinction. These
don't need the DB/HTTP stack at all, so they bypass the `client` fixture and
monkeypatch the provider-selection seam directly.
"""
import pytest
from pydantic import BaseModel

import services.ai_provider as ai_provider


class _DummySchema(BaseModel):
    value: str


def test_retry_then_succeed(monkeypatch):
    """First call returns invalid JSON; the retry returns valid output --
    generate_json() must succeed on the second attempt, not raise."""
    calls = {"count": 0}

    class FlakyProvider(ai_provider.BaseProvider):
        name = "flaky"

        def generate_raw(self, prompt, *, temperature, context, schema):
            calls["count"] += 1
            if calls["count"] == 1:
                return "this is not JSON at all"
            return '{"value": "ok"}'

    monkeypatch.setattr(ai_provider, "_get_active_provider", lambda api_key=None: FlakyProvider())

    result = ai_provider.generate_json("prompt", _DummySchema)

    assert result.value == "ok"
    assert calls["count"] == 2


def test_invalid_output_after_retry_raises(monkeypatch):
    """Both attempts return invalid output -- generate_json() must raise
    AIInvalidResponseError, not silently return something wrong."""

    class AlwaysBadProvider(ai_provider.BaseProvider):
        name = "bad"

        def generate_raw(self, prompt, *, temperature, context, schema):
            return "still not JSON"

    monkeypatch.setattr(ai_provider, "_get_active_provider", lambda api_key=None: AlwaysBadProvider())

    with pytest.raises(ai_provider.AIInvalidResponseError):
        ai_provider.generate_json("prompt", _DummySchema)


def test_provider_unreachable_propagates_without_retry(monkeypatch):
    """A connection-level failure must propagate immediately as the typed
    error with a friendly message -- and must NOT be retried the way invalid
    JSON output is, since retrying a dead connection just doubles the wait."""
    calls = {"count": 0}

    class UnreachableProvider(ai_provider.BaseProvider):
        name = "unreachable"

        def generate_raw(self, prompt, *, temperature, context, schema):
            calls["count"] += 1
            raise ai_provider.AIProviderUnreachableError(
                "Could not reach Ollama. Start Ollama and try again."
            )

    monkeypatch.setattr(ai_provider, "_get_active_provider", lambda api_key=None: UnreachableProvider())

    with pytest.raises(ai_provider.AIProviderUnreachableError, match="Start Ollama"):
        ai_provider.generate_json("prompt", _DummySchema)

    assert calls["count"] == 1
