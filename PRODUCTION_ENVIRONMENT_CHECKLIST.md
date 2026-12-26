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
- `OTP_MAILER_URL` is currently not wired to an HTTP mailer implementation.
  Render Free blocks outbound SMTP on ports 25, 465, and 587, so customer
  email-OTP flows need a separately approved free HTTPS mail integration.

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

- `TMS_PROVIDER=dellivery`, `TMS_USE_MOCK=false`
- `TMS_MOCK_IN_PROCESS`, `MOCK_TMS_SYNTHETIC_ONLY` for the competition demo
- `DELLIVERY_TMS_BASE_URL`, `DELLIVERY_TMS_PROVISIONING_API_KEY`
- `TMS_BASE_URL` and `TMS_API_KEY` only for the legacy adapter or a separately
  authorized local sandbox smoke test; do not configure a shared tenant key
  for the Dellivery production runtime
- `TMS_RATE_LIMIT`, `TMS_MAX_RETRIES`, `TMS_TIMEOUT_SECONDS`,
  `TMS_WEBHOOK_PUBLIC_BASE_URL`
- `ENABLE_DEMO_MODE`, `DEMO_TMS_API_KEY`, `ENABLE_EVAL_ENDPOINTS`
- `SUPPORTED_LANGUAGES`, `REMINDER_INTERVAL_MINUTES`,
  `REMINDER_POLL_SECONDS`, `VOICE_PROVIDER`

## Frontend build variables

No secret may use a `VITE_*` variable. API calls are relative and are routed
through the Vercel proxy function. Set `API_BACKEND_ORIGIN` as a server-side
Vercel environment variable to the verified HTTPS backend origin; there is no
required API-key frontend value.

## Checklist before enabling traffic

- [ ] Final Vercel origin(s) in `CORS_ORIGINS`; no wildcard with credentials.
- [ ] `SESSION_COOKIE_SECURE=true`; same-origin rewrite verified on actual
  HTTPS domain; cookie remains HttpOnly and SameSite=Lax.
- [ ] Stable, high-entropy session, OTP HMAC, tenant fingerprint, and Fernet
  keys exist in the secret store; recovery escrow/rotation owners assigned.
- [ ] Neon runtime URL is pooled and migration URL is direct/unpooled, using
  the intended project and least-privilege roles.
- [ ] Keep Neon Free usage below its per-project compute, database storage,
  and egress quotas; no quota overage or paid upgrade is allowed for this demo.
- [ ] Render URLs, TMS URL, and webhook callback are verified with owners.
- [ ] `DELLIVERY_TMS_BASE_URL` is the TMS-owner-confirmed HTTPS host; never use
  a guessed or placeholder hostname.
- [ ] TMS provisioning credential, tenant API credentials and Fernet
  encryption keys are present in protected secret storage only.
- [ ] Official TMS authorization, schemas, webhook event shape, idempotency
  and sandbox behavior are verified before enabling live traffic.
- [ ] AI live flag remains false until provider access, costs, quotas, and PII
  terms are approved.
- [ ] Production values are absent from Git, Vercel client bundles, logs,
  build arguments, and screenshots.
- [ ] All environment names match `backend/app/core/config.py` and this list.

The live Render Blueprint uses `DATABASE_URL_UNPOOLED` as a secret entry,
sets cookies Secure, disables demo/evaluation/live AI, and selects the official
Dellivery adapter with mock mode off. The separate free competition-demo
Blueprint selects in-process, synthetic-only Mock TMS and no second TMS
service. This does not prove actual hosted values are present or correct.
