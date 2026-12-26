"""Comprehensive automated tests for Gemini -> Groq -> Deterministic fallback."""
import asyncio
import json
from unittest.mock import patch

import httpx
import pytest
import respx
from pydantic import ValidationError

from app.agents.graph import run_conversation_turn
from app.agents.intents import Intent, Language
from app.agents.llm import (
    AllLLMProvidersFailed,
    IntentResult,
    LLMProviderError,
    LLMService,
)
from app.agents.safety import safety_engine
from app.core.config import Settings, settings


def _make_intent(intent: Intent = Intent.RESCHEDULE, language: Language = Language.ENGLISH) -> IntentResult:
    return IntentResult(language=language, intent=intent, confidence=0.92)


def _http_error(code: int) -> httpx.HTTPStatusError:
    req = httpx.Request("POST", "https://example.invalid/llm")
    resp = httpx.Response(code, request=req)
    return httpx.HTTPStatusError(f"HTTP {code}", request=req, response=resp)


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setattr(settings, "google_api_key", "test-gemini-key")
    monkeypatch.setattr(settings, "groq_api_key", "test-groq-key")
    monkeypatch.setattr(settings, "llm_primary_provider", "gemini")
    monkeypatch.setattr(settings, "llm_fallback_provider", "groq")
    monkeypatch.setattr(settings, "llm_max_retries", 1)
    monkeypatch.setattr(settings, "llm_cooldown_seconds", 60.0)
    svc = LLMService()
    svc.reset_state()
    return svc


@pytest.mark.asyncio
async def test_1_gemini_succeeds_normally(service):
    called = []

    async def fake_gemini(_ctx):
        called.append("gemini")
        return _make_intent(), 50, 20

    async def fake_groq(_ctx):
        called.append("groq")
        return _make_intent(), 50, 20

    with patch.object(service, "_call_gemini", side_effect=fake_gemini), patch.object(
        service, "_call_groq", side_effect=fake_groq
    ):
        outcome = await service.extract_intent_with_metadata("Deliver tomorrow morning")

    assert outcome.provider == "gemini"
    assert outcome.fallback_used is False
    assert called == ["gemini"]
    assert service.get_health_snapshot()["providers"]["gemini"]["success_count"] == 1


@pytest.mark.asyncio
async def test_2_gemini_429_falls_back_to_groq(service):
    async def fake_gemini(_ctx):
        raise _http_error(429)

    async def fake_groq(_ctx):
        return _make_intent(Intent.HUMAN_SUPPORT), 40, 15

    with patch.object(service, "_call_gemini", side_effect=fake_gemini), patch.object(
        service, "_call_groq", side_effect=fake_groq
    ):
        outcome = await service.extract_intent_with_metadata("Need help")

    assert outcome.provider == "groq"
    assert outcome.fallback_used is True
    assert outcome.result.intent == Intent.HUMAN_SUPPORT
    snap = service.get_health_snapshot()
    assert snap["providers"]["gemini"]["failure_count"] == 1
    assert snap["providers"]["groq"]["fallback_in_count"] == 1


@pytest.mark.asyncio
async def test_3_gemini_503_falls_back_to_groq(service):
    async def fake_gemini(_ctx):
        raise _http_error(503)

    async def fake_groq(_ctx):
        return _make_intent(Intent.OFF_TOPIC), 30, 10

    with patch.object(service, "_call_gemini", side_effect=fake_gemini), patch.object(
        service, "_call_groq", side_effect=fake_groq
    ):
        outcome = await service.extract_intent_with_metadata("How is the weather?")

    assert outcome.provider == "groq"
    assert outcome.fallback_used is True


@pytest.mark.asyncio
async def test_4_gemini_timeout_falls_back_to_groq(service):
    async def fake_gemini(_ctx):
        raise TimeoutError()

    async def fake_groq(_ctx):
        return _make_intent(Intent.SWITCH_PREPAID), 35, 12

    with patch.object(service, "_call_gemini", side_effect=fake_gemini), patch.object(
        service, "_call_groq", side_effect=fake_groq
    ):
        outcome = await service.extract_intent_with_metadata("Pay online")

    assert outcome.provider == "groq"
    assert any("timeout" in e for e in outcome.provider_errors)


@pytest.mark.asyncio
async def test_5_gemini_invalid_structured_output_falls_back(service):
    async def fake_gemini(_ctx):
        raise ValueError("invalid JSON schema")

    async def fake_groq(_ctx):
        return _make_intent(Intent.CONFIRM_RTO), 30, 10

    with patch.object(service, "_call_gemini", side_effect=fake_gemini), patch.object(
        service, "_call_groq", side_effect=fake_groq
    ):
        outcome = await service.extract_intent_with_metadata("Return it")

    assert outcome.provider == "groq"
    assert any("invalid_structured_output" in e for e in outcome.provider_errors)


@pytest.mark.asyncio
async def test_6_gemini_auth_error_does_not_retry_and_trips_circuit(service):
    attempts = 0

    async def fake_gemini(_ctx):
        nonlocal attempts
        attempts += 1
        raise _http_error(401)

    async def fake_groq(_ctx):
        return _make_intent(), 20, 10

    with patch.object(service, "_call_gemini", side_effect=fake_gemini), patch.object(
        service, "_call_groq", side_effect=fake_groq
    ):
        outcome = await service.extract_intent_with_metadata("Deliver tomorrow")

    assert attempts == 1  # permanent auth error must NOT be retried
    assert outcome.provider == "groq"
    assert service.get_health_snapshot()["providers"]["gemini"]["circuit_state"] == "open"


@pytest.mark.asyncio
async def test_7_groq_429_causes_all_providers_failed(service):
    async def fail_gemini(_ctx):
        raise _http_error(503)

    async def fail_groq(_ctx):
        raise _http_error(429)

    with (
        patch.object(service, "_call_gemini", side_effect=fail_gemini),
        patch.object(service, "_call_groq", side_effect=fail_groq),
        pytest.raises(AllLLMProvidersFailed) as exc,
    ):
        await service.extract_intent_with_metadata("Hello")

    assert "rate_limit_429" in str(exc.value)
    assert service.get_health_snapshot()["deterministic_fallback_count"] == 1


@pytest.mark.asyncio
async def test_8_groq_invalid_output_fails_safely(service):
    async def fail_gemini(_ctx):
        raise LLMProviderError("gemini", "timeout", retryable=False)

    async def bad_groq(_ctx):
        raise json.JSONDecodeError("bad", "{", 1)

    with (
        patch.object(service, "_call_gemini", side_effect=fail_gemini),
        patch.object(service, "_call_groq", side_effect=bad_groq),
        pytest.raises(AllLLMProvidersFailed) as exc,
    ):
        await service.extract_intent_with_metadata("Help")

    assert "invalid_structured_output" in str(exc.value)


@pytest.mark.asyncio
async def test_9_and_10_deterministic_fallback_and_safe_clarification():
    # When both LLM providers fail, deterministic LangGraph handles valid reschedule
    state = await run_conversation_turn(
        {
            "customer_message": "Please deliver tomorrow morning",
            "ndr_reason": "FUTURE_DELIVERY_REQUESTED",
            "language": "en",
        }
    )
    assert state["pending_action"] == "reschedule"
    assert state["confirmation_received"] is False

    # Ambiguous message produces clarification, never an unauthorized action
    ambig = await run_conversation_turn(
        {
            "customer_message": "blorb xyz??",
            "ndr_reason": "CUSTOMER_NOT_REACHABLE",
            "language": "en",
        }
    )
    assert ambig.get("pending_action") is None
    assert ambig.get("confirmation_received") is not True
    assert ambig.get("replies")


@pytest.mark.asyncio
async def test_11_provider_switch_preserves_context(service):
    seen_contexts = []

    async def fail_gemini(ctx):
        seen_contexts.append(json.loads(ctx))
        raise _http_error(503)

    async def ok_groq(ctx):
        seen_contexts.append(json.loads(ctx))
        return _make_intent(), 20, 10

    with patch.object(service, "_call_gemini", side_effect=fail_gemini), patch.object(
        service, "_call_groq", side_effect=ok_groq
    ):
        await service.extract_intent_with_metadata(
            "Same slot please",
            safe_context={"ndr_reason": "FUTURE_DELIVERY_REQUESTED", "pending_action": "reschedule"},
        )

    assert len(seen_contexts) == 3  # 2 Gemini attempts (1 retry) + 1 Groq fallback
    expected_ctx = seen_contexts[0]["conversation_context"]
    assert all(c["conversation_context"] == expected_ctx for c in seen_contexts)


@pytest.mark.asyncio
async def test_14_multilingual_across_providers(service):
    cases = [
        ("Deliver tomorrow", Language.ENGLISH),
        ("Kal shaam ko", Language.HINGLISH),
        ("कल सुबह डिलीवरी", Language.HINDI),
        ("நாளை காலை", Language.TAMIL),
    ]
    for msg, lang in cases:
        async def fail_g(_ctx):
            raise _http_error(429)

        async def ok_q(_ctx, _lang=lang):
            return _make_intent(Intent.RESCHEDULE, _lang), 20, 10

        with patch.object(service, "_call_gemini", side_effect=fail_g), patch.object(
            service, "_call_groq", side_effect=ok_q
        ):
            out = await service.extract_intent_with_metadata(msg)
            assert out.result.language == lang


@pytest.mark.asyncio
async def test_15_pii_masking_applies_to_both_providers(service):
    raw_msg = "Call me at 9876543210 or email user@example.com, pincode 560001"
    masked = safety_engine.mask_pii(raw_msg).masked_text
    seen = []

    async def fail_g(ctx):
        seen.append(ctx)
        raise _http_error(503)

    async def ok_q(ctx):
        seen.append(ctx)
        return _make_intent(), 20, 10

    with patch.object(service, "_call_gemini", side_effect=fail_g), patch.object(
        service, "_call_groq", side_effect=ok_q
    ):
        await service.extract_intent_with_metadata(masked)

    for payload in seen:
        assert "9876543210" not in payload
        assert "user@example.com" not in payload


@pytest.mark.asyncio
async def test_16_recovery_to_primary_after_cooldown(service, monkeypatch):
    monkeypatch.setattr(settings, "llm_cooldown_seconds", 0.01)

    async def fail_g(_ctx):
        raise _http_error(401)  # opens circuit immediately

    async def ok_q(_ctx):
        return _make_intent(), 20, 10

    with patch.object(service, "_call_gemini", side_effect=fail_g), patch.object(
        service, "_call_groq", side_effect=ok_q
    ):
        out1 = await service.extract_intent_with_metadata("first")
    assert out1.provider == "groq"
    assert service.get_health_snapshot()["providers"]["gemini"]["circuit_state"] == "open"

    await asyncio.sleep(0.05)

    async def recovered_g(_ctx):
        return _make_intent(), 20, 10

    with patch.object(service, "_call_gemini", side_effect=recovered_g):
        out2 = await service.extract_intent_with_metadata("second")
    assert out2.provider == "gemini"
    assert service.get_health_snapshot()["providers"]["gemini"]["circuit_state"] == "closed"


@pytest.mark.asyncio
async def test_18_stop_overrides_normal_processing():
    state = await run_conversation_turn(
        {
            "customer_message": "STOP",
            "ndr_reason": "FUTURE_DELIVERY_REQUESTED",
            "language": "en",
            "pending_action": "reschedule",
        }
    )
    assert state["opted_out"] is True
    assert state["intent"] == "opt_out"
    assert state["pending_action"] == "opt_out"
    assert state["confirmation_received"] is False


def test_gemini_model_uses_configured_output_token_cap(service, monkeypatch):
    captured = {}

    class FakeModel:
        def with_structured_output(self, _schema):
            return self

    def fake_constructor(**kwargs):
        captured.update(kwargs)
        return FakeModel()

    monkeypatch.setattr(settings, "llm_max_output_tokens", 73)
    monkeypatch.setattr("app.agents.llm.ChatGoogleGenerativeAI", fake_constructor)
    service.model = None

    service.get_model()

    assert captured["max_tokens"] == 73


def test_llm_output_token_cap_rejects_invalid_configuration():
    base = {"database_url": "postgresql+asyncpg://127.0.0.1/test"}
    assert Settings(**base).llm_max_output_tokens == 512
    assert Settings(**base, llm_max_output_tokens=8192).llm_max_output_tokens == 8192
    for value in (0, -1, 8193):
        with pytest.raises(ValidationError):
            Settings(**base, llm_max_output_tokens=value)


@pytest.mark.asyncio
async def test_groq_request_uses_configured_output_token_cap(service, monkeypatch):
    monkeypatch.setattr(settings, "llm_max_output_tokens", 91)
    intent = _make_intent().model_dump(mode="json")
    with respx.mock as router:
        route = router.post(
            f"{settings.groq_base_url.rstrip('/')}/chat/completions"
        ).mock(
            return_value=httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": json.dumps(intent)}}],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 8},
                },
            )
        )
        await service._call_groq("{}")

    request_body = json.loads(route.calls.last.request.content)
    assert request_body["max_completion_tokens"] == 91
