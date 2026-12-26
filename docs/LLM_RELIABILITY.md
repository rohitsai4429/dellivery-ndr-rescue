# Multi-LLM Reliability & Fallback Architecture

## Overview

Dellivery NDR Rescue AI uses a provider-independent intent-extraction layer implemented in `backend/app/agents/llm.py` with three ordered tiers:

1. **Primary provider:** Google Gemini (`gemini-3.5-flash-lite` by default via `GEMINI_MODEL` / `LLM_MODEL`). Google currently lists this model in its model catalog.
2. **Secondary provider:** Groq (`openai/gpt-oss-120b` by default via `GROQ_MODEL`, using strict `json_schema` structured outputs). Groq currently lists this model and its 131,072-token context and 65,536-token maximum output.
3. **Final fallback:** Deterministic LangGraph rule-based intent extraction and business validation (`ENABLE_DETERMINISTIC_FALLBACK=true`).

Execution flow:

`Customer Message → PII Masking → Gemini → Groq fallback (if needed) → Deterministic fallback (if both fail) → Business Validation → Customer Confirmation → TMS Action → Response`

## Provider Selection & Environment Configuration

All variables are documented in `.env.example` (no secrets committed):

- `GOOGLE_API_KEY` — Gemini API credential (local/dashboard secret).
- `GROQ_API_KEY` — Groq API credential (local/dashboard secret; **required before live Groq verification**).
- `GEMINI_MODEL` / `LLM_MODEL` — Gemini model identifier (backward-compatible).
- `GROQ_MODEL` — Groq production model supporting strict JSON Schema structured outputs (`openai/gpt-oss-120b`).
- `LLM_PRIMARY_PROVIDER` (`gemini`) / `LLM_FALLBACK_PROVIDER` (`groq`).
- `LLM_TIMEOUT_SECONDS` (`15`), `LLM_MAX_RETRIES` (`2`), `LLM_MAX_OUTPUT_TOKENS` (`512`), `LLM_COOLDOWN_SECONDS` (`60`).
- `ENABLE_DETERMINISTIC_FALLBACK` (`true`), `ENABLE_LIVE_LLM_IN_CHAT` (`true`).

## Retry, Timeout, and Circuit-Breaking Behavior

- **Transient errors** (HTTP `429`, HTTP `5xx`, timeouts, network errors): retried up to `LLM_MAX_RETRIES` with bounded exponential backoff (capped at `1.0s`), then falls through to the next provider.
- **Permanent auth/configuration errors** (HTTP `401`/`403`, missing or invalid API key): **never retried**; circuit breaker opens immediately for `LLM_COOLDOWN_SECONDS`.
- **Invalid structured output** (`ValidationError`, `JSONDecodeError`, schema mismatch): not retried; recorded as failure and immediately falls through.
- **Circuit breaker:** per-provider state (`closed` → `open` → `half_open` after cooldown expires). Allows automatic recovery to Gemini once healthy.

## Structured Output Consistency & Safety Boundaries

- Both Gemini and Groq validate against the exact same Pydantic `IntentResult` schema (`language`, `intent`, `confidence`, `extracted_data`).
- Groq uses `response_format: { type: "json_schema", strict: true }` with `additionalProperties: false`.
- **PII masking runs before either provider is called.** Raw phone numbers, emails, card numbers, pincodes, AWBs, and addresses are never sent to external models.
- All LLM output is treated as untrusted. Neither provider can execute database writes, TMS mutations, refunds, discounts, or confirmations.
- `STOP` / opt-out and human takeover are enforced **before** any LLM invocation.

## Observability

`GET /api/operations/system/health` (authenticated operator endpoint) exposes:
- `llm_multi_provider.primary_provider`, `secondary_provider`, `active_mode`
- Per-provider `status`, `configured`, `circuit_state`, `success_count`, `failure_count`, `fallback_in_count`, `fallback_out_count`, `last_error`, `last_latency_ms`, `estimated_input_tokens`, `estimated_output_tokens`, `estimated_cost_inr`.
- Providers are **never** reported healthy solely because an API key is present.

## Cost Considerations

- The code's cost counters are estimates, not billing records or hard spending limits. Gemini token counts are estimated from text length; Groq usage comes from response usage fields when supplied. Counts and totals are held in process memory and reset on restart.
- Default cost model assumptions (configurable in `backend/app/core/config.py`) predate the current provider price sheets and must be reconciled with the account's actual plan and exchange-rate policy before using the displayed INR totals for budget decisions:
  - Gemini input/output: ₹8.5 / ₹34.0 per 1M tokens.
  - Groq input/output: ₹13.0 / ₹51.0 per 1M tokens.
- Deterministic fallback incurs ₹0 LLM token cost.

## Test Evidence & Known Limitations

- **Automated fallback suite:** `backend/tests/test_llm_fallback.py` verifies normal Gemini success, HTTP 429/503/timeout/invalid-output failover to Groq, permanent 401 no-retry circuit break, Groq 429/invalid-output double-failure fallback, deterministic clarification, context preservation, multilingual handling (en/hi/hinglish/ta), PII masking across both providers, cooldown recovery to Gemini, and STOP priority.
- **Live provider verification:** Not performed in this review. No provider API calls were made because a live call can incur charges and current authorization/billing controls were not checked.
- Historical evaluations and mocked provider tests demonstrate application behavior only; they are not proof of current credentials, provider availability, or production billing configuration.

## Production gaps

- Both provider requests now set `LLM_MAX_OUTPUT_TOKENS` (default `512`). The limit bounds generated output length; it does not cap total spend or provider-side reasoning/billing beyond that request parameter.
- Circuit breakers, counters, and estimated spend are process-local. They do not coordinate across Render replicas and are not durable monitoring or spend controls.
- Provider account-specific quotas, spend limits, billing tier, API-key permissions, and service terms have not been verified. Google states its quota depends on project/tier; Groq states its rate limits apply at organization level. Confirm these in the provider consoles before enabling live traffic.
- Model IDs are present in current provider catalogs, but no billable production-config request was made. Keep `ENABLE_LIVE_LLM_IN_CHAT=false` until credentials, account limits, data handling, cost policy, and an authorized bounded test are approved.
