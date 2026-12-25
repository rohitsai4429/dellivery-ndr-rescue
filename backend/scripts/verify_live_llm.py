"""Bounded live Gemini + Groq verification script (never prints secrets)."""
import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.graph import run_conversation_turn
from app.agents.llm import AllLLMProvidersFailed, LLMService
from app.agents.safety import safety_engine
from app.core.config import settings

CASES = [
    ("en", "Please deliver tomorrow morning", "reschedule"),
    ("hinglish", "Kal shaam ko delivery kar dena", "reschedule"),
    ("hi", "कल सुबह डिलीवरी कर देना", "reschedule"),
    ("ta", "நாளை காலை டெலிவரி செய்யுங்கள்", "reschedule"),
]


async def run() -> None:
    report: dict = {
        "google_api_key_configured": bool(settings.google_api_key.strip()),
        "groq_api_key_configured": bool(settings.groq_api_key.strip()),
        "gemini_model": settings.effective_gemini_model,
        "groq_model": settings.groq_model,
        "gemini_live": [],
        "groq_live": [],
        "fallback_gemini_to_groq": None,
        "double_failure_deterministic": None,
    }

    svc = LLMService()
    svc.reset_state()

    # 1. Bounded live Gemini checks (4 calls)
    for lang, msg, expected in CASES:
        masked = safety_engine.mask_pii(msg).masked_text
        try:
            ctx = json.dumps({"current_date": "2026-12-24", "conversation_context": {}, "customer_message": masked}, ensure_ascii=False)
            res, in_tok, out_tok = await svc._call_gemini(ctx)
            report["gemini_live"].append({
                "lang": lang, "ok": True, "intent": res.intent.value,
                "detected_lang": res.language.value, "expected": expected,
                "match": res.intent.value == expected,
                "confidence": res.confidence, "in_tok": in_tok, "out_tok": out_tok,
            })
        except Exception as exc:
            report["gemini_live"].append({"lang": lang, "ok": False, "error": f"{type(exc).__name__}: {str(exc)[:180]}"})

    # 2. Bounded live Groq checks (4 calls)
    for lang, msg, expected in CASES:
        masked = safety_engine.mask_pii(msg).masked_text
        try:
            ctx = json.dumps({"current_date": "2026-12-24", "conversation_context": {}, "customer_message": masked}, ensure_ascii=False)
            res, in_tok, out_tok = await svc._call_groq(ctx)
            report["groq_live"].append({
                "lang": lang, "ok": True, "intent": res.intent.value,
                "detected_lang": res.language.value, "expected": expected,
                "match": res.intent.value == expected,
                "confidence": res.confidence, "in_tok": in_tok, "out_tok": out_tok,
            })
        except Exception as exc:
            report["groq_live"].append({"lang": lang, "ok": False, "error": f"{type(exc).__name__}: {str(exc)[:180]}"})

    # 3. Simulated Gemini 503 -> LIVE Groq fallback (1 call)
    svc.reset_state()
    req = httpx.Request("POST", "https://example.invalid/gemini")
    resp = httpx.Response(503, request=req)

    async def fail_gemini(_ctx):
        raise httpx.HTTPStatusError("Simulated 503", request=req, response=resp)

    try:
        with patch.object(svc, "_call_gemini", side_effect=fail_gemini):
            out = await svc.extract_intent_with_metadata("Please deliver tomorrow morning")
        report["fallback_gemini_to_groq"] = {
            "ok": True,
            "provider": out.provider,
            "fallback_used": out.fallback_used,
            "intent": out.result.intent.value,
            "latency_ms": out.latency_ms,
            "cost_inr": out.estimated_cost_inr,
            "errors": out.provider_errors,
        }
    except Exception as exc:
        report["fallback_gemini_to_groq"] = {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:180]}"}

    # 4. Simulated both providers failing -> deterministic fallback & safe clarification
    svc.reset_state()

    async def fail_groq(_ctx):
        raise httpx.HTTPStatusError("Simulated 429", request=req, response=httpx.Response(429, request=req))

    caught_all_failed = False
    try:
        with patch.object(svc, "_call_gemini", side_effect=fail_gemini), patch.object(svc, "_call_groq", side_effect=fail_groq):
            await svc.extract_intent_with_metadata("Please deliver tomorrow morning")
    except AllLLMProvidersFailed:
        caught_all_failed = True

    det_res = await run_conversation_turn({
        "customer_message": "Please deliver tomorrow morning",
        "ndr_reason": "FUTURE_DELIVERY_REQUESTED",
        "language": "en",
    })
    det_ambig = await run_conversation_turn({
        "customer_message": "blorb xyz??",
        "ndr_reason": "CUSTOMER_NOT_REACHABLE",
        "language": "en",
    })
    report["double_failure_deterministic"] = {
        "all_providers_failed_caught": caught_all_failed,
        "deterministic_pending_action": det_res.get("pending_action"),
        "deterministic_confirmation_received": det_res.get("confirmation_received"),
        "ambiguous_pending_action": det_ambig.get("pending_action"),
        "ambiguous_has_reply": bool(det_ambig.get("replies")),
    }

    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(run())
