import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import httpx
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field, ValidationError

from app.agents.intents import Intent, Language
from app.agents.prompts import INTENT_EXTRACTION_PROMPT
from app.core.config import settings

logger = logging.getLogger(__name__)


class ExtractedData(BaseModel):
    delivery_date: str | None = None
    slot: str | None = None

    line1: str | None = None
    landmark: str | None = None
    city: str | None = None
    pincode: str | None = None

    reason: str | None = None


class IntentResult(BaseModel):
    language: Language
    intent: Intent

    confidence: float = Field(ge=0, le=1)

    extracted_data: ExtractedData = Field(default_factory=ExtractedData)


class LLMProviderError(RuntimeError):
    """Classified error raised by an LLM provider."""

    def __init__(
        self,
        provider: str,
        reason: str,
        *,
        retryable: bool = False,
        permanent_auth: bool = False,
        status_code: int | None = None,
    ):
        super().__init__(f"{provider}: {reason}")
        self.provider = provider
        self.reason = reason
        self.retryable = retryable
        self.permanent_auth = permanent_auth
        self.status_code = status_code


class AllLLMProvidersFailed(RuntimeError):
    """Raised when every configured LLM provider failed or was skipped."""

    def __init__(self, errors: list[str]):
        super().__init__(f"All LLM providers failed: {'; '.join(errors)}")
        self.errors = errors


@dataclass
class LLMCallOutcome:
    result: IntentResult
    provider: str
    fallback_used: bool
    latency_ms: float
    estimated_input_tokens: int = 0
    estimated_output_tokens: int = 0
    estimated_cost_inr: float = 0.0
    provider_errors: list[str] = field(default_factory=list)


@dataclass
class ProviderStats:
    name: str
    model: str = ""
    circuit_state: str = "closed"  # closed | open | half_open
    consecutive_failures: int = 0
    cooldown_until_monotonic: float = 0.0
    success_count: int = 0
    failure_count: int = 0
    fallback_out_count: int = 0
    fallback_in_count: int = 0
    last_status: str = "unknown"  # unknown | healthy | degraded | unavailable | not_configured
    last_error: str | None = None
    last_latency_ms: float | None = None
    last_checked_at: str | None = None
    estimated_input_tokens: int = 0
    estimated_output_tokens: int = 0
    estimated_cost_inr: float = 0.0

    def is_open(self, now_mono: float) -> bool:
        if self.circuit_state != "open":
            return False
        if now_mono >= self.cooldown_until_monotonic:
            self.circuit_state = "half_open"
            return False
        return True

    def record_success(
        self,
        latency_ms: float,
        input_tokens: int,
        output_tokens: int,
        cost_inr: float,
    ) -> None:
        self.circuit_state = "closed"
        self.consecutive_failures = 0
        self.cooldown_until_monotonic = 0.0
        self.success_count += 1
        self.last_status = "healthy"
        self.last_error = None
        self.last_latency_ms = round(latency_ms, 2)
        self.last_checked_at = datetime.now(UTC).isoformat()
        self.estimated_input_tokens += input_tokens
        self.estimated_output_tokens += output_tokens
        self.estimated_cost_inr = round(self.estimated_cost_inr + cost_inr, 6)

    def record_failure(
        self,
        error_label: str,
        *,
        cooldown_seconds: float,
        threshold: int = 2,
        open_immediately: bool = False,
    ) -> None:
        self.failure_count += 1
        self.consecutive_failures += 1
        self.last_status = "degraded"
        self.last_error = error_label
        self.last_checked_at = datetime.now(UTC).isoformat()
        if open_immediately or self.consecutive_failures >= threshold:
            self.circuit_state = "open"
            self.cooldown_until_monotonic = time.monotonic() + max(0.0, cooldown_seconds)

    def snapshot(self, *, configured: bool) -> dict:
        if not configured:
            status = "not_configured"
        else:
            status = self.last_status
        return {
            "provider": self.name,
            "model": self.model,
            "configured": configured,
            "status": status,
            "circuit_state": self.circuit_state,
            "consecutive_failures": self.consecutive_failures,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "fallback_in_count": self.fallback_in_count,
            "fallback_out_count": self.fallback_out_count,
            "last_error": self.last_error,
            "last_latency_ms": self.last_latency_ms,
            "last_checked_at": self.last_checked_at,
            "estimated_input_tokens": self.estimated_input_tokens,
            "estimated_output_tokens": self.estimated_output_tokens,
            "estimated_cost_inr": self.estimated_cost_inr,
        }


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4) if text else 0


def _classify_exception(provider: str, exc: Exception) -> LLMProviderError:
    if isinstance(exc, LLMProviderError):
        return exc
    if isinstance(exc, (ValidationError, json.JSONDecodeError, ValueError, TypeError)):
        return LLMProviderError(provider, f"invalid_structured_output:{type(exc).__name__}", retryable=False)
    if isinstance(exc, (httpx.TimeoutException, TimeoutError, asyncio.TimeoutError)):
        return LLMProviderError(provider, "timeout", retryable=True)
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code in (401, 403):
            return LLMProviderError(provider, f"auth_error_{code}", retryable=False, permanent_auth=True, status_code=code)
        if code == 429:
            return LLMProviderError(provider, "rate_limit_429", retryable=True, status_code=429)
        if 500 <= code < 600:
            return LLMProviderError(provider, f"server_error_{code}", retryable=True, status_code=code)
        return LLMProviderError(provider, f"http_error_{code}", retryable=False, status_code=code)
    msg = str(exc).lower()
    if any(tok in msg for tok in ("401", "403", "api key not valid", "unauthenticated", "permission denied", "invalid_api_key")):
        return LLMProviderError(provider, "auth_error", retryable=False, permanent_auth=True)
    if "429" in msg or "rate limit" in msg or "quota" in msg or "resource_exhausted" in msg:
        return LLMProviderError(provider, "rate_limit_429", retryable=True, status_code=429)
    if any(tok in msg for tok in ("500", "502", "503", "504", "overloaded", "unavailable")):
        return LLMProviderError(provider, "server_error_5xx", retryable=True)
    if "timeout" in msg or "timed out" in msg:
        return LLMProviderError(provider, "timeout", retryable=True)
    if isinstance(exc, (httpx.HTTPError, OSError)):
        return LLMProviderError(provider, f"network_error:{type(exc).__name__}", retryable=True)
    return LLMProviderError(provider, type(exc).__name__, retryable=False)


def _groq_json_schema() -> dict:
    return {
        "name": "intent_result",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "language": {"type": "string", "enum": [l.value for l in Language]},
                "intent": {"type": "string", "enum": [i.value for i in Intent]},
                "confidence": {"type": "number"},
                "extracted_data": {
                    "type": "object",
                    "properties": {
                        "delivery_date": {"type": ["string", "null"]},
                        "slot": {"type": ["string", "null"]},
                        "line1": {"type": ["string", "null"]},
                        "landmark": {"type": ["string", "null"]},
                        "city": {"type": ["string", "null"]},
                        "pincode": {"type": ["string", "null"]},
                        "reason": {"type": ["string", "null"]},
                    },
                    "required": [
                        "delivery_date",
                        "slot",
                        "line1",
                        "landmark",
                        "city",
                        "pincode",
                        "reason",
                    ],
                    "additionalProperties": False,
                },
            },
            "required": ["language", "intent", "confidence", "extracted_data"],
            "additionalProperties": False,
        },
    }


class LLMService:
    def __init__(self):
        self.model = None
        self._stats: dict[str, ProviderStats] = {
            "gemini": ProviderStats(name="gemini", model=settings.effective_gemini_model),
            "groq": ProviderStats(name="groq", model=settings.groq_model),
        }
        self._deterministic_fallback_count = 0
        self._last_active_mode = "deterministic"

    def reset_state(self) -> None:
        """Reset circuit-breaker and cached model state (useful for tests)."""
        self.model = None
        self._stats = {
            "gemini": ProviderStats(name="gemini", model=settings.effective_gemini_model),
            "groq": ProviderStats(name="groq", model=settings.groq_model),
        }
        self._deterministic_fallback_count = 0
        self._last_active_mode = "deterministic"

    def _is_configured(self, provider: str) -> bool:
        if provider == "gemini":
            return bool(settings.google_api_key.strip())
        if provider == "groq":
            return bool(settings.groq_api_key.strip())
        return False

    def has_any_configured_provider(self) -> bool:
        return self._is_configured("gemini") or self._is_configured("groq")

    def provider_order(self) -> list[str]:
        order: list[str] = []
        for name in (settings.llm_primary_provider, settings.llm_fallback_provider):
            norm = (name or "").strip().lower()
            if norm in ("gemini", "groq") and norm not in order:
                order.append(norm)
        return order or ["gemini", "groq"]

    def record_deterministic_fallback(self) -> None:
        self._deterministic_fallback_count += 1
        self._last_active_mode = "deterministic"

    def get_model(self):
        if self.model is None:
            if not settings.google_api_key:
                raise LLMProviderError("gemini", "not_configured", permanent_auth=True)
            self.model = ChatGoogleGenerativeAI(
                model=settings.effective_gemini_model,
                google_api_key=settings.google_api_key,
                temperature=0,
                timeout=settings.llm_timeout_seconds,
                max_tokens=settings.llm_max_output_tokens,
                max_retries=0,  # retries managed deterministically by LLMService
            ).with_structured_output(IntentResult)
        return self.model

    async def _call_gemini(self, context_json: str) -> tuple[IntentResult, int, int]:
        if not settings.google_api_key.strip():
            raise LLMProviderError("gemini", "not_configured", permanent_auth=True)
        model = self.get_model()
        raw = await asyncio.wait_for(
            model.ainvoke(
                [
                    ("system", INTENT_EXTRACTION_PROMPT),
                    ("human", context_json),
                ]
            ),
            timeout=settings.llm_timeout_seconds,
        )
        validated = IntentResult.model_validate(raw)
        in_tok = _estimate_tokens(INTENT_EXTRACTION_PROMPT + context_json)
        out_tok = _estimate_tokens(validated.model_dump_json())
        return validated, in_tok, out_tok

    async def _call_groq(self, context_json: str) -> tuple[IntentResult, int, int]:
        api_key = settings.groq_api_key.strip()
        if not api_key:
            raise LLMProviderError("groq", "not_configured", permanent_auth=True)
        url = f"{settings.groq_base_url.rstrip('/')}/chat/completions"
        payload = {
            "model": settings.groq_model,
            "temperature": 0,
            "max_completion_tokens": settings.llm_max_output_tokens,
            "messages": [
                {"role": "system", "content": INTENT_EXTRACTION_PROMPT},
                {"role": "user", "content": context_json},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": _groq_json_schema(),
            },
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content) if isinstance(content, str) else content
        validated = IntentResult.model_validate(parsed)
        usage = data.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens") or _estimate_tokens(INTENT_EXTRACTION_PROMPT + context_json))
        out_tok = int(usage.get("completion_tokens") or _estimate_tokens(validated.model_dump_json()))
        return validated, in_tok, out_tok

    def _estimate_cost_inr(self, provider: str, in_tok: int, out_tok: int) -> float:
        if provider == "groq":
            return round(
                (in_tok * settings.cost_groq_input_per_1m_inr + out_tok * settings.cost_groq_output_per_1m_inr)
                / 1_000_000,
                6,
            )
        return round(
            (in_tok * settings.cost_llm_input_per_1m_inr + out_tok * settings.cost_llm_output_per_1m_inr)
            / 1_000_000,
            6,
        )

    async def _invoke_with_retries(
        self,
        provider: str,
        context_json: str,
    ) -> tuple[IntentResult, int, int, float]:
        max_attempts = max(1, 1 + int(settings.llm_max_retries))
        caller = self._call_gemini if provider == "gemini" else self._call_groq
        last_err: LLMProviderError | None = None
        for attempt in range(1, max_attempts + 1):
            started = time.perf_counter()
            try:
                result, in_tok, out_tok = await caller(context_json)
                latency_ms = (time.perf_counter() - started) * 1000
                return result, in_tok, out_tok, latency_ms
            except Exception as exc:
                err = _classify_exception(provider, exc)
                last_err = err
                if not err.retryable or attempt >= max_attempts:
                    raise err from exc
                await asyncio.sleep(min(0.25 * (2 ** (attempt - 1)), 1.0))
        raise last_err or LLMProviderError(provider, "unknown_failure")

    async def extract_intent_with_metadata(
        self,
        masked_message: str,
        safe_context: dict | None = None,
    ) -> LLMCallOutcome:
        context = {
            "current_date": datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat(),
            "conversation_context": safe_context or {},
            "customer_message": masked_message,
        }
        context_json = json.dumps(context, ensure_ascii=False)
        order = self.provider_order()
        errors: list[str] = []

        for idx, provider in enumerate(order):
            stats = self._stats.setdefault(provider, ProviderStats(name=provider))
            stats.model = (
                settings.effective_gemini_model if provider == "gemini" else settings.groq_model
            )

            if not self._is_configured(provider):
                stats.last_status = "not_configured"
                errors.append(f"{provider}:not_configured")
                continue

            if stats.is_open(time.monotonic()):
                errors.append(f"{provider}:circuit_open")
                continue

            try:
                result, in_tok, out_tok, latency_ms = await self._invoke_with_retries(
                    provider, context_json
                )
                cost_inr = self._estimate_cost_inr(provider, in_tok, out_tok)
                stats.record_success(latency_ms, in_tok, out_tok, cost_inr)
                fallback_used = idx > 0 or bool(errors)
                if fallback_used:
                    stats.fallback_in_count += 1
                    primary = order[0]
                    if primary != provider and primary in self._stats:
                        self._stats[primary].fallback_out_count += 1
                self._last_active_mode = provider
                return LLMCallOutcome(
                    result=result,
                    provider=provider,
                    fallback_used=fallback_used,
                    latency_ms=round(latency_ms, 2),
                    estimated_input_tokens=in_tok,
                    estimated_output_tokens=out_tok,
                    estimated_cost_inr=cost_inr,
                    provider_errors=errors,
                )
            except LLMProviderError as err:
                stats.record_failure(
                    err.reason,
                    cooldown_seconds=settings.llm_cooldown_seconds,
                    threshold=1 if err.permanent_auth else 2,
                    open_immediately=err.permanent_auth,
                )
                errors.append(f"{provider}:{err.reason}")
                logger.warning(
                    "LLM provider %s failed (%s); continuing fallback chain",
                    provider,
                    err.reason,
                )

        self.record_deterministic_fallback()
        raise AllLLMProvidersFailed(errors)

    async def extract_intent(
        self,
        masked_message: str,
        safe_context: dict | None = None,
    ) -> IntentResult:
        outcome = await self.extract_intent_with_metadata(masked_message, safe_context)
        return outcome.result

    def get_health_snapshot(self) -> dict:
        order = self.provider_order()
        primary = order[0]
        secondary = order[1] if len(order) > 1 else None
        providers = {}
        for name in ("gemini", "groq"):
            stats = self._stats.setdefault(name, ProviderStats(name=name))
            stats.model = (
                settings.effective_gemini_model if name == "gemini" else settings.groq_model
            )
            providers[name] = stats.snapshot(configured=self._is_configured(name))
        total_success = sum(p["success_count"] for p in providers.values())
        total_fallbacks = sum(p["fallback_in_count"] for p in providers.values()) + self._deterministic_fallback_count
        return {
            "primary_provider": primary,
            "secondary_provider": secondary,
            "active_mode": self._last_active_mode,
            "deterministic_fallback_enabled": settings.enable_deterministic_fallback,
            "deterministic_fallback_count": self._deterministic_fallback_count,
            "total_llm_successes": total_success,
            "total_fallbacks": total_fallbacks,
            "providers": providers,
        }


llm_service = LLMService()
