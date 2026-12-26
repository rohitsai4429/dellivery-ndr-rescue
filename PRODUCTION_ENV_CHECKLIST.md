# Production environment checklist

Set these in the hosting provider's secret/environment settings. The checked-in
`.env.example` contains blank placeholders and non-secret local defaults only.
Never commit live values or paste them into support logs.

## Required or release-critical names

- `APP_ENV`
- `DEBUG`
- `APP_VERSION`
- `DATABASE_URL`
- `DATABASE_URL_UNPOOLED`
- `SESSION_SECRET`
- `SESSION_TTL_HOURS`
- `SESSION_COOKIE_SECURE`
- `CORS_ORIGINS`
- `TENANT_FINGERPRINT_KEY`
- `OPERATIONS_TENANT_KEYS`
- `EVALUATION_CREDENTIAL_ENCRYPTION_KEY`
- `EVALUATION_CREDENTIAL_ENCRYPTION_KEYS`
- `TMS_USE_MOCK`
- `ALLOW_PRODUCTION_MOCK_TMS`
- `TMS_PROVIDER`
- `TMS_BASE_URL`
- `TMS_API_KEY`
- `TMS_MOCK_URL`
- `TMS_MOCK_IN_PROCESS`
- `MOCK_TMS_SYNTHETIC_ONLY`
- `TMS_RATE_LIMIT`
- `TMS_MAX_RETRIES`
- `TMS_TIMEOUT_SECONDS`
- `ENABLE_EVAL_ENDPOINTS`
- `ENABLE_DEMO_MODE`
- `DEMO_TMS_API_KEY`

## Feature-dependent names

- `OTP_HMAC_SECRET`
- `OTP_EMAIL_PROVIDER`
- `BREVO_API_KEY`
- `BREVO_SENDER_EMAIL`
- `BREVO_SENDER_NAME`
- `SMTP_HOST`
- `SMTP_PORT`
- `SMTP_USERNAME`
- `SMTP_PASSWORD`
- `SMTP_FROM_EMAIL`
- `SMTP_FROM_NAME`
- `SMTP_USE_TLS`
- `TMS_WEBHOOK_PUBLIC_BASE_URL`
- `GOOGLE_API_KEY`
- `GOOGLE_CLIENT_ID`
- `GROQ_API_KEY`
- `LLM_MODEL`
- `GEMINI_MODEL`
- `GROQ_MODEL`
- `LLM_PRIMARY_PROVIDER`
- `LLM_FALLBACK_PROVIDER`
- `LLM_TIMEOUT_SECONDS`
- `LLM_MAX_RETRIES`
- `LLM_COOLDOWN_SECONDS`
- `ENABLE_DETERMINISTIC_FALLBACK`
- `ENABLE_LIVE_LLM_IN_CHAT`
- `SUPPORTED_LANGUAGES`
- `REMINDER_INTERVAL_MINUTES`
- `REMINDER_POLL_SECONDS`
- `VOICE_PROVIDER`
- Frontend build variable: `VITE_GOOGLE_CLIENT_ID`
- Competition-demo frontend build variable:
  `VITE_COMPETITION_DEMO_MODE=true` (public, for Cloudflare Pages production
  targeting Mock TMS)
- Cloudflare Pages runtime binding: `API_BACKEND_ORIGIN` (bare HTTPS backend
  origin; server-side only, never `VITE_API_BACKEND_ORIGIN`)

## Before enabling traffic

- `DEBUG=false`; `SESSION_COOKIE_SECURE=true`; exact HTTPS CORS origins only.
- Use unique, high-entropy keys per environment and a deliberate rotation plan.
- Keep the demo key separate from every tenant key. Do not use production
  customer credentials in demo/mock flows.
- Production Mock TMS is permitted only for the competition demo when
  `APP_ENV=production`, `TMS_PROVIDER=mock`, `TMS_USE_MOCK=true`,
  `ALLOW_PRODUCTION_MOCK_TMS=true`, and `ENABLE_DEMO_MODE=true` are all set.
  The isolated free competition demo additionally requires
  `TMS_MOCK_IN_PROCESS=true` and `MOCK_TMS_SYNTHETIC_ONLY=true`; it does not
  configure `TMS_MOCK_URL` or a second Render service. The live Dellivery mode
  uses `TMS_PROVIDER=dellivery`,
  `TMS_USE_MOCK=false`, and `ALLOW_PRODUCTION_MOCK_TMS=false`.
- The frontend banner is controlled independently by the Cloudflare Pages build-time
  `VITE_COMPETITION_DEMO_MODE` value; set it to `true` only for the demo and
  verify the backend's actual `tms_provider`/`tms_mode` via `/ready`.
- Keep evaluation routes disabled unless the deployment is specifically
  authorized for that purpose.
- Confirm provider database TLS, connection limits, backup retention, and
  restore access. Keep runtime and migration URLs distinct when supported.
- Ensure no secret is prefixed with `VITE_`; Vite variables are public in the
  built frontend. The backend proxy origin is a Pages runtime binding, not a
  frontend build variable.
- Set the public webhook URL only after HTTPS DNS and routing are verified.
