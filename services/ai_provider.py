"""Single entry point for every AI call in the app: generate_json(). No file
outside this module imports google.genai (or, in Part 2, talks HTTP to
Ollama) -- that keeps provider selection, error interpretation, timeouts, and
JSON extraction/validation in exactly one place.

AI_PROVIDER selects the active provider:
  mock   -- deterministic fake responses, no network (dev + tests)
  gemini -- current google-genai implementation
  ollama -- local model via Ollama's HTTP API (Part 2; not implemented here)
"""
import json
import logging
import re
import typing
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from typing import Any, Optional

from pydantic import TypeAdapter, ValidationError as PydanticValidationError

# Looked up as module attributes (not `from core.config import AI_PROVIDER, ...`)
# so tests can override core.config.AI_PROVIDER (e.g. to "mock") after this
# module has already been imported, regardless of import order -- same reason
# api/deps.py's get_db() does the same thing for core.database.SessionLocal.
from core import config as _config

logger = logging.getLogger(__name__)


# ============================================================================
# ERROR TYPES -- every provider maps its own failures onto these, so callers
# (services/*.py, and eventually api/routers/*.py) only ever need to handle
# this one small vocabulary regardless of which provider is active.
# ============================================================================


class AIProviderError(Exception):
    """Base for all AI-provider-related failures."""


class AIProviderUnreachableError(AIProviderError):
    """Can't connect to the provider at all (Ollama down, Gemini unreachable)."""


class AIModelNotFoundError(AIProviderError):
    """The configured model isn't available (Ollama: not pulled)."""


class AIProviderTimeoutError(AIProviderError):
    """The provider didn't respond within the configured timeout."""


class AIOutOfMemoryError(AIProviderError):
    """The provider ran out of memory serving the request (Ollama/GPU)."""


class AIAuthError(AIProviderError):
    """Bad/missing credentials (Gemini API key)."""


class AIRateLimitError(AIProviderError):
    """Provider-side rate limiting / quota exhaustion."""


class AIInvalidResponseError(AIProviderError):
    """The provider responded, but the output never became valid JSON matching
    the expected shape, even after one retry."""


def interpret_error(error: Exception, provider: str) -> AIProviderError:
    """Maps a raw underlying exception (SDK error, httpx error, ...) onto one
    of the typed errors above, provider-aware -- Gemini and Ollama fail in
    different ways and need different messages. Never raises; returns the
    mapped error for the caller to raise.
    """
    error_str = str(error).lower()

    if provider == "gemini":
        if "401" in error_str or "invalid api key" in error_str or "unauthenticated" in error_str:
            return AIAuthError("Invalid Gemini API key. Check GEMINI_API_KEY and try again.")
        if "429" in error_str or "rate_limit" in error_str or "quota" in error_str:
            return AIRateLimitError("Gemini rate limit exceeded. Please wait a moment and try again.")
        if isinstance(error, FutureTimeoutError) or "timeout" in error_str or "deadline exceeded" in error_str:
            return AIProviderTimeoutError(
                f"Gemini request took longer than {_config.GEMINI_TIMEOUT}s. Please try again."
            )
        if "503" in error_str or "unavailable" in error_str:
            return AIProviderUnreachableError(
                "Gemini service is temporarily unavailable. Please try again later."
            )
        if "context" in error_str or "token" in error_str or "length" in error_str:
            return AIInvalidResponseError("Prompt too long for Gemini's context window.")
        return AIProviderError(f"Unexpected Gemini error: {error}")

    if provider == "ollama":
        # Populated for real in Part 2 (OllamaProvider). Kept here now so the
        # dispatch structure doesn't need to change when that lands.
        if "connect" in error_str or "connection refused" in error_str or "max retries exceeded" in error_str:
            return AIProviderUnreachableError("Could not reach Ollama. Start Ollama and try again.")
        if "404" in error_str or "not found" in error_str:
            return AIModelNotFoundError("Model not downloaded. Run: ollama pull <model>")
        if "timeout" in error_str or "timed out" in error_str:
            return AIProviderTimeoutError("Ollama took too long to respond. Try again, or try a shorter syllabus.")
        if "out of memory" in error_str or "cuda" in error_str or "oom" in error_str:
            return AIOutOfMemoryError(
                "Ollama ran out of GPU memory. Try a shorter syllabus or reduce OLLAMA_NUM_CTX."
            )
        return AIProviderError(f"Unexpected Ollama error: {error}")

    return AIProviderError(f"Unexpected error: {error}")


# ============================================================================
# JSON EXTRACTION -- the one parsing path, replacing the three divergent ones
# that used to live in ai_service.py (object-only) and tqs_service.py
# (object, plus a separate inline array parser for the batch path).
# ============================================================================

_CODE_BLOCK_PATTERN = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


def _extract_json(text: str) -> Any:
    if not text or not text.strip():
        raise ValueError("Empty response from AI provider")

    match = _CODE_BLOCK_PATTERN.search(text)
    candidate = match.group(1) if match else text

    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        pass

    # Fall back to scanning for the first balanced {...} or [...] substring --
    # covers a response with explanatory prose before/after the JSON.
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start = candidate.find(open_ch)
        if start == -1:
            continue
        depth = 0
        for i in range(start, len(candidate)):
            if candidate[i] == open_ch:
                depth += 1
            elif candidate[i] == close_ch:
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(candidate[start : i + 1])
                    except json.JSONDecodeError:
                        break

    raise ValueError(f"Could not extract valid JSON from AI response: {text[:200]!r}")


# ============================================================================
# PROVIDERS
# ============================================================================


class BaseProvider:
    name = "base"

    def generate_raw(self, prompt: str, *, temperature: float, context: dict) -> str:
        raise NotImplementedError

    def is_reachable(self) -> bool:
        raise NotImplementedError


class MockProvider(BaseProvider):
    """Deterministic fake responses matching every schema above -- no network,
    no API cost. `context["slot_ids"]` (if present) gets embedded into each
    mock question_text so tests can tell which slot a fake question came from.
    """

    name = "mock"

    def generate_raw(self, prompt: str, *, temperature: float, context: dict) -> str:
        context = context or {}
        kind = context.get("kind")

        if kind == "syllabus_extraction":
            return json.dumps(
                {
                    "course_code": "MOCK101",
                    "course_title": "Mock Course",
                    "semester": "1st",
                    "academic_year": "2025-2026",
                    "instructor": "Mock Instructor",
                    "total_hours": 40,
                    "learning_outcomes": ["Mock learning outcome 1", "Mock learning outcome 2"],
                }
            )

        slot_ids = context.get("slot_ids") or [None]
        with_rubric = bool(context.get("rubric"))
        items = [self._mock_item(kind, slot_id, with_rubric) for slot_id in slot_ids]

        if context.get("is_batch"):
            return json.dumps(items)
        return json.dumps(items[0])

    @staticmethod
    def _mock_item(kind: Optional[str], slot_id: Optional[str], with_rubric: bool) -> dict:
        text = f"Mock question for {slot_id}" if slot_id else "Mock question"

        if kind == "mcq":
            return {
                "question_text": text,
                "choices": ["Mock A", "Mock B", "Mock C", "Mock D"],
                "correct_answer": "A",
            }
        if kind in ("short_answer", "identification"):
            item: dict = {"question_text": text, "answer_key": "Mock answer key"}
            if with_rubric and kind == "short_answer":
                item["rubric"] = {"criteria": ["Mock criterion 1", "Mock criterion 2"]}
            return item
        if kind in ("essay", "problem_solving", "drawing_diagram"):
            item = {"question_text": text, "sample_answer": "Mock sample answer"}
            if with_rubric:
                item["rubric"] = {"criteria": ["Mock criterion 1", "Mock criterion 2"]}
            return item
        raise ValueError(f"MockProvider: unknown kind {kind!r}")

    def is_reachable(self) -> bool:
        return True


class GeminiProvider(BaseProvider):
    """Wraps the existing google-genai integration. Temperature is accepted
    for interface parity but NOT forwarded to the SDK call in this pass --
    none of the proven-working calls ever passed it, and guessing at a
    config shape google-genai might reject isn't worth the risk of breaking
    a call that works today. Can be revisited once that shape is confirmed.
    """

    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout: float):
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._client = None

    def _get_client(self):
        if self._client is None:
            import google.genai as genai

            self._client = genai.Client(api_key=self._api_key)
        return self._client

    def generate_raw(self, prompt: str, *, temperature: float, context: dict) -> str:
        client = self._get_client()

        def _call():
            return client.models.generate_content(model=self._model, contents=prompt)

        try:
            # A real wall-clock timeout regardless of whatever the SDK's own
            # timeout plumbing does or doesn't honor internally.
            with ThreadPoolExecutor(max_workers=1) as pool:
                response = pool.submit(_call).result(timeout=self._timeout)
        except Exception as e:
            raise interpret_error(e, "gemini") from e

        text = response.text if hasattr(response, "text") else None
        if not text:
            try:
                text = response.candidates[0].content.parts[0].text
            except Exception:
                text = None
        if not text or not text.strip():
            raise AIInvalidResponseError("Gemini returned an empty response.")
        return text

    def is_reachable(self) -> bool:
        # Decision: report "configured", not a live call -- no API cost spent
        # just to answer /health.
        return True


def get_provider_status() -> "tuple[str, str]":
    """(provider_name, status) for /health. Never raises."""
    provider = _config.AI_PROVIDER
    if provider == "mock":
        return "mock", "mock"
    if provider == "gemini":
        return "gemini", "configured" if _config.GEMINI_API_KEY else "not_configured"
    if provider == "ollama":
        return "ollama", "not_implemented"  # Part 2 replaces this with a real check
    return provider, "unknown"


def _get_active_provider(api_key: Optional[str] = None) -> BaseProvider:
    provider = _config.AI_PROVIDER
    if provider == "mock":
        return MockProvider()
    if provider == "gemini":
        key = api_key or _config.GEMINI_API_KEY
        if not key:
            raise AIAuthError("GEMINI_API_KEY is not configured.")
        return GeminiProvider(api_key=key, model=_config.GEMINI_MODEL, timeout=_config.GEMINI_TIMEOUT)
    if provider == "ollama":
        raise AIProviderError("AI_PROVIDER=ollama is not implemented yet.")
    raise AIProviderError(f"Unknown AI_PROVIDER: {provider!r}")


# ============================================================================
# THE interface -- every caller in services/pdf_service.py and
# services/tqs_service.py goes through this, and nothing else.
# ============================================================================


def generate_json(
    prompt: str,
    schema: Any,
    *,
    context: Optional[dict] = None,
    api_key: Optional[str] = None,
    temperature: float = 0.7,
) -> Any:
    """Calls the active provider and returns `schema`-validated output.

    `schema` is a Pydantic model class for a single object, or `List[Model]`
    for a batch of them. On invalid JSON or a schema mismatch, retries once
    (same prompt -- small models are often just inconsistent run-to-run, not
    wrong in a way a different prompt would fix) before raising
    AIInvalidResponseError. Connection/timeout/auth errors from the provider
    itself are never retried here -- they propagate immediately.
    """
    ctx = dict(context or {})
    ctx.setdefault("is_batch", typing.get_origin(schema) is list)

    provider = _get_active_provider(api_key)
    adapter = TypeAdapter(schema)

    last_error: Optional[Exception] = None
    for attempt in range(2):
        raw_text = provider.generate_raw(prompt, temperature=temperature, context=ctx)
        try:
            parsed = _extract_json(raw_text)
            return adapter.validate_python(parsed)
        except (ValueError, PydanticValidationError, TypeError) as e:
            last_error = e
            logger.warning(
                f"[ai_provider] Invalid output on attempt {attempt + 1}/2 ({provider.name}): {e}"
            )

    raise AIInvalidResponseError(f"AI returned invalid or malformed output after retry: {last_error}")
