# Production Environment Checklist

Set values only in the approved provider secret/configuration dashboards.
This file intentionally contains names and policy, never secret values.

## Backend environment variable names

### Required core and database

- `APP_ENV`, `DEBUG`, `APP_VERSION`
- `DATABASE_URL`, `DATABASE_URL_UNPOOLED`
- `SESSION_SECRET`, `SESSION_TTL_HOURS`, `SESSION_COOKIE_SECURE`
- `CORS_ORIGINS`
- `OPERATIONS_TENANT_KEYS`
- `TENANT_FINGERPRINT_KEY`
- `EVALUATION_CREDENTIAL_ENCRYPTION_KEY` or
  `EVALUATION_CREDENTIAL_ENCRYPTION_KEYS`

### Customer identity and email

- `GOOGLE_CLIENT_ID`
- `OTP_HMAC_SECRET`
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`
- `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME`, `SMTP_USE_TLS`

### AI providers

- `GOOGLE_API_KEY`, `GROQ_API_KEY`
- `GEMINI_MODEL` or `LLM_MODEL`, `GROQ_MODEL`, `GROQ_BASE_URL`
- `LLM_PRIMARY_PROVIDER`, `LLM_FALLBACK_PROVIDER`
- `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, `LLM_MAX_OUTPUT_TOKENS`,
  `LLM_COOLDOWN_SECONDS`
- `ENABLE_LIVE_LLM_IN_CHAT`, `ENABLE_DETERMINISTIC_FALLBACK`
- `COST_LLM_INPUT_PER_1M_INR`, `COST_LLM_OUTPUT_PER_1M_INR`,
  `COST_GROQ_INPUT_PER_1M_INR`, `COST_GROQ_OUTPUT_PER_1M_INR`

### TMS / demo / operations

- `TMS_BASE_URL`, `TMS_API_KEY`, `TMS_USE_MOCK`, `TMS_MOCK_URL`
- `TMS_RATE_LIMIT`, `TMS_MAX_RETRIES`, `TMS_TIMEOUT_SECONDS`,
  `TMS_WEBHOOK_PUBLIC_BASE_URL`
- `ENABLE_DEMO_MODE`, `DEMO_TMS_API_KEY`, `ENABLE_EVAL_ENDPOINTS`
- `SUPPORTED_LANGUAGES`, `REMINDER_INTERVAL_MINUTES`,
  `REMINDER_POLL_SECONDS`, `VOICE_PROVIDER`

## Frontend build variables

No secret may use a `VITE_*` variable. API calls are relative and are routed
through `frontend/vercel.json`; there is no required API-key frontend value.

## Checklist before enabling traffic

- [ ] Final Vercel origin(s) in `CORS_ORIGINS`; no wildcard with credentials.
- [ ] `SESSION_COOKIE_SECURE=true`; same-origin rewrite verified on actual
  HTTPS domain; cookie remains HttpOnly and SameSite=Lax.
- [ ] Stable, high-entropy session, OTP HMAC, tenant fingerprint, and Fernet
  keys exist in the secret store; recovery escrow/rotation owners assigned.
- [ ] Neon runtime URL is pooled and migration URL is direct/unpooled, using
  the intended project and least-privilege roles.
- [ ] Render URLs, TMS URL, and webhook callback are verified with owners.
- [ ] TMS is not switched off mock mode until official contract and
  authorization are verified.
- [ ] AI live flag remains false until provider access, costs, quotas, and PII
  terms are approved.
- [ ] Production values are absent from Git, Vercel client bundles, logs,
  build arguments, and screenshots.
- [ ] All environment names match `backend/app/core/config.py` and this list.

The current Render Blueprint uses `DATABASE_URL_UNPOOLED` as a secret entry,
sets cookies Secure, disables demo/evaluation/live AI, and keeps mock TMS on.
It does not prove actual hosted values are present or correct.
