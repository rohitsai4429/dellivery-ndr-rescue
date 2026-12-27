# Security & Privacy Controls

## 1. PII Protection
- `SafetyEngine.mask_pii()` runs **before** LLM prompts, message persistence, and ordinary logs.
- Masks emails, Indian mobile numbers, card-like digit sequences, 6-digit pincodes, AWB tokens, UPI IDs, declared names, street address lines, plus known shipment customer name/phone/address values.
- Raw customer datasets (`datasets/ndr_events.jsonl`, `datasets/sample_conversations.jsonl`) are gitignored and never committed.

## 2. Encryption at Rest & Key Rotation
- `EncryptedJSON` TypeDecorator encrypts `conversations.state`, `tms_actions.payload`, and `tms_actions.response` using Fernet (`fernet:v1:` prefix).
- `conversations.encrypted_tms_credential` stores per-conversation evaluation/tenant TMS keys encrypted at rest.
- `EVALUATION_CREDENTIAL_ENCRYPTION_KEYS` supports ordered multi-key keyring rotation (first key encrypts new rows, remaining keys decrypt historical rows).
- `TENANT_FINGERPRINT_KEY` keeps HMAC-SHA256 tenant identifiers stable across encryption-key rotations.
- Live DB migration `3ab72ed0c614` successfully backfilled all pre-existing rows (verified on PostgreSQL 16).

## 3. Authentication & Tenant Isolation
- Every `/api/operations/*` endpoint requires authentication via `X-Operations-Key` or signed `HttpOnly`, `SameSite=Lax` session cookie (`POST /api/auth/login`).
- No operations keys or TMS keys are embedded in frontend build variables (`VITE_*`) or browser JavaScript.
- Every operations query joins and filters by `tenant_id`. Cross-tenant resource IDs return `404`.
- `DEMO_ADMIN_KEY` is compared server-side and can issue only a signed `demo_admin` session for the seeded demo tenant while demo mode, in-process mock TMS, and synthetic-only mode are active. It is distinct from `OPERATIONS_TENANT_KEYS` and TMS credentials.
- Customer sessions are separately signed HttpOnly cookies. Customer shipment and conversation routes filter by both authenticated `customer_id` and tenant; cross-customer IDs return `404`. Ambiguous duplicate customer emails fail closed.
- Customer passwords use salted PBKDF2-SHA256 and legacy demo hashes are upgraded on successful login. Synthetic demo credentials are public fixtures, not production user credentials.
- Anonymous demo endpoints are allowed only in mock mode and are disabled if the demo key resolves to any configured operations tenant. Demo-admin sessions do not add the demo fingerprint to `OPERATIONS_TENANT_KEYS`; session verification binds their tenant ID to the current demo credential and safe mock configuration.
- `mock_tms` isolates shipment mutations and idempotency records per SHA-256 hash of `X-API-Key`.
- `TMSClient` fails closed when given an explicitly empty key (never falls back to global `TMS_API_KEY`).

## 4. Prompt Injection & Action Authorization
- System prompt treats customer text as untrusted data.
- Gemini only extracts structured intent (`IntentResult`); it has **zero tool execution privileges**.
- Consequential actions require:
  1. Exact normalized confirmation (explicit negatives always win).
  2. Deterministic `BusinessValidator` pass.
  3. Brand-specific `allowed_actions` and `supported_languages` check.
  4. Pincode serviceability check (for `update_address`).
  5. Active opt-out and human-takeover guards.

## 5. STOP & Opt-Out Compliance
- Evaluated before human-takeover and busy-processing guards.
- Persisted locally immediately (`shipment.opted_out = True`, `conversation.status = "opted_out"`).
- Cancels all queued reminders in the same transaction.
- Subsequent customer messages receive no automated outreach.

## 6. Path Traversal, XSS & Error Safety
- Evaluation report download validates `Path(name).name == name`, extension allowlist (`.json`, `.csv`, `.md`), and `is_relative_to(REPORTS_DIR)`.
- React renders all user/agent messages as plain text (no `dangerouslySetInnerHTML`).
- Nginx production config sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy`.
- API errors return safe summaries without stack traces or raw credentials.

## 7. Login Rate Limiting & Brute-Force Protection
- `backend/app/core/login_limiter.py` stores failed attempts in PostgreSQL so separate backend processes share the same sliding-window state (10 failed attempts per 60s) for `/api/auth/login` (client IP) and `/api/customer/auth/login` (client IP + email).
- A transaction-scoped PostgreSQL advisory lock serializes threshold checks for each hashed key. Only HMAC/SHA-256 key digests are persisted; raw IP/email keys are not stored in the limiter table.
- Exceeded limits return HTTP `429 Too Many Requests` with a `Retry-After` header. Successful login clears the failure counter.
- Process-shared behavior is covered by `backend/tests/test_login_limiter_integration.py`; the test requires PostgreSQL and must be included in the release verification run.

## 8. Residual Risks & Recommendations
- Enable `SESSION_COOKIE_SECURE=true` behind HTTPS in production.
- Confirm the PostgreSQL-shared limiter integration test against the intended non-production database before release; review cleanup/retention behavior for expired attempt rows under sustained traffic.
- Add per-operator identity/RBAC if multiple staff members share a tenant.
- Configure external secret manager (Render Env Secrets / AWS/GCP Secret Manager) instead of `.env` files in production.
- Triage the 9 previously reported npm dependency advisories once network access to the npm registry is available.
- Replace simulated outbound messaging/voice adapters only with authorized provider accounts and customer consent.
