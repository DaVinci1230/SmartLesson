"""Single entry point for every AI call in the app: generate_json(). No file
outside this module imports google.genai or talks HTTP to Ollama directly --
that keeps provider selection, error interpretation, timeouts, and JSON
extraction/validation in exactly one place.

AI_PROVIDER selects the active provider:
  mock   -- deterministic fake responses, no network (dev + tests)
  gemini -- current google-genai implementation
  ollama -- local model via Ollama's HTTP API
"""
import json
import logging
import re
import typing
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from typing import Any, Optional

import httpx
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
        # OllamaProvider.generate_raw() detects most of these directly (HTTP
        # status + body), with the right model name interpolated -- this
        # branch is the fallback for exceptions OllamaProvider doesn't
        # pattern-match itself (e.g. an httpx.ConnectError's exact text).
        if "connect" in error_str or "connection refused" in error_str or "max retries exceeded" in error_str:
            return AIProviderUnreachableError("Could not reach Ollama. Start Ollama and try again.")
        if "404" in error_str or "not found" in error_str:
            return AIModelNotFoundError(f"Model not downloaded. Run: ollama pull {_config.OLLAMA_MODEL}")
        if "timeout" in error_str or "timed out" in error_str:
            return AIProviderTimeoutError(
                "The AI took too long to respond. Try again, or try a shorter syllabus."
            )
        if "out of memory" in error_str or "cuda" in error_str or "oom" in error_str:
            return AIOutOfMemoryError(
                f"Ollama ran out of memory running {_config.OLLAMA_MODEL}. "
                "Try a smaller model, or reduce OLLAMA_NUM_CTX."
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

    def generate_raw(self, prompt: str, *, temperature: float, context: dict, schema: Any) -> str:
        raise NotImplementedError

    def is_reachable(self) -> bool:
        raise NotImplementedError


def _json_schema_for(schema: Any) -> dict:
    """Builds the JSON schema Ollama's `format` field expects. `schema` is
    either a Pydantic model class (single object) or `List[Model]` (batch)."""
    if typing.get_origin(schema) is list:
        item_type = typing.get_args(schema)[0]
        return {"type": "array", "items": item_type.model_json_schema()}
    return schema.model_json_schema()


class MockProvider(BaseProvider):
    """Deterministic fake responses matching every schema above -- no network,
    no API cost. `context["slot_ids"]` (if present) gets embedded into each
    mock question_text so tests can tell which slot a fake question came from.
    """

    name = "mock"

    def generate_raw(self, prompt: str, *, temperature: float, context: dict, schema: Any = None) -> str:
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

    def generate_raw(self, prompt: str, *, temperature: float, context: dict, schema: Any = None) -> str:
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


class OllamaProvider(BaseProvider):
    """Local model via Ollama's HTTP API. Structured output: `format` is set
    to the expected JSON schema (built from the Pydantic model/List[Model]
    passed to generate_json()), which is the single biggest lever for getting
    a small model to actually produce valid, on-shape JSON.
    """

    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float, num_ctx: int):
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._num_ctx = num_ctx
        # connect=3s (decision 2): fail fast if Ollama isn't even listening,
        # rather than hanging for the full read timeout on a dead port.
        self._timeout = httpx.Timeout(connect=3.0, read=timeout, write=timeout, pool=timeout)

    def generate_raw(self, prompt: str, *, temperature: float, context: dict, schema: Any) -> str:
        payload = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "format": _json_schema_for(schema),
            "options": {"temperature": temperature, "num_ctx": self._num_ctx},
        }

        try:
            resp = httpx.post(f"{self._base_url}/api/chat", json=payload, timeout=self._timeout)
        except httpx.ConnectError as e:
            raise AIProviderUnreachableError("Could not reach Ollama. Start Ollama and try again.") from e
        except httpx.TimeoutException as e:
            raise AIProviderTimeoutError(
                "The AI took too long to respond. Try again, or try a shorter syllabus."
            ) from e
        except Exception as e:
            raise interpret_error(e, "ollama") from e

        if resp.status_code == 404:
            raise AIModelNotFoundError(f"Model not downloaded. Run: ollama pull {self._model}")

        if resp.status_code >= 400:
            body_lower = resp.text.lower()
            # Best-effort detection -- Ollama's own OOM error text isn't
            # formally documented; this is a reasonable guess worth
            # confirming against the real error during manual testing.
            if "out of memory" in body_lower or "cuda" in body_lower or "oom" in body_lower:
                raise AIOutOfMemoryError(
                    f"Ollama ran out of memory running {self._model}. "
                    "Try a smaller model, or reduce OLLAMA_NUM_CTX."
                )
            raise AIProviderError(f"Ollama returned HTTP {resp.status_code}: {resp.text[:300]}")

        try:
            data = resp.json()
            content = data.get("message", {}).get("content", "")
        except Exception as e:
            raise AIInvalidResponseError(f"Ollama response was not valid JSON envelope: {e}") from e

        if not content or not content.strip():
            raise AIInvalidResponseError("Ollama returned an empty response.")
        return content

    def is_reachable(self) -> bool:
        try:
            resp = httpx.get(f"{self._base_url}/api/tags", timeout=3.0)
            resp.raise_for_status()
            return True
        except Exception:
            return False


def _ollama_health() -> str:
    """Live GET /api/tags -- reachability AND whether OLLAMA_MODEL is actually
    pulled, encoded into one status string for HealthResponse.ai_provider_status.
    """
    try:
        resp = httpx.get(f"{_config.OLLAMA_BASE_URL.rstrip('/')}/api/tags", timeout=3.0)
        resp.raise_for_status()
    except Exception:
        return "unreachable"

    try:
        installed = [m.get("name", "") for m in resp.json().get("models", [])]
    except Exception:
        return "reachable_model_unknown"

    target = _config.OLLAMA_MODEL
    # Ollama's /api/tags often reports "name:tag" (e.g. "llama3.2:3b") -- match
    # exactly or by the base name before ":" so a configured "llama3.2:3b"
    # still matches an installed "llama3.2:3b" (and vice versa).
    target_base = target.split(":")[0]
    if any(name == target or name.split(":")[0] == target_base for name in installed):
        return "reachable_model_installed"
    return "reachable_model_missing"


def get_provider_status() -> "tuple[str, str]":
    """(provider_name, status) for /health. Never raises.

    ai_provider_status possible values:
      mock                       -- AI_PROVIDER=mock
      configured / not_configured -- AI_PROVIDER=gemini
      unreachable / reachable_model_installed / reachable_model_missing /
      reachable_model_unknown    -- AI_PROVIDER=ollama
    """
    provider = _config.AI_PROVIDER
    if provider == "mock":
        return "mock", "mock"
    if provider == "gemini":
        return "gemini", "configured" if _config.GEMINI_API_KEY else "not_configured"
    if provider == "ollama":
        return "ollama", _ollama_health()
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
        return OllamaProvider(
            base_url=_config.OLLAMA_BASE_URL,
            model=_config.OLLAMA_MODEL,
            timeout=_config.OLLAMA_TIMEOUT,
            num_ctx=_config.OLLAMA_NUM_CTX,
        )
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
        raw_text = provider.generate_raw(prompt, temperature=temperature, context=ctx, schema=schema)
        try:
            parsed = _extract_json(raw_text)
            return adapter.validate_python(parsed)
        except (ValueError, PydanticValidationError, TypeError) as e:
            last_error = e
            logger.warning(
                f"[ai_provider] Invalid output on attempt {attempt + 1}/2 ({provider.name}): {e}"
            )

    raise AIInvalidResponseError(f"AI returned invalid or malformed output after retry: {last_error}")
