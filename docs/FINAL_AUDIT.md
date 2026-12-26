# Independent Final Security Audit

Reviewed independently across backend, mock TMS, frontend, database migrations, evaluation harness, and Git hygiene.

## Summary of Controls Verified

| Area | Check | Result | Evidence |
|---|---|---|---|
| Cross-tenant isolation | All operations queries filter by `tenant_id`; cross-tenant returns 404 | **PASS** | `test_operations_queries_are_tenant_scoped`, live auth checks |
| Mock TMS isolation | Shipments & idempotency bucketed by SHA-256 of `X-API-Key` | **PASS** | `test_mock_tms_store_isolates_tenants`, live Scenario N |
| Empty credential fallback | Explicit empty `api_key=""` raises `ValueError` | **PASS** | `test_empty_explicit_api_key_does_not_fall_back_to_global_key` |
| Auth & session cookies | HttpOnly `SameSite=Lax` HMAC-signed cookies + constant-time `compare_digest` | **PASS** | `test_session_cookie_auth_flow` |
| Frontend secret hygiene | Zero `VITE_*` API keys embedded in bundle | **PASS** | Inspected `frontend/src/*` and `dist/` build |
| Encryption at rest | Fernet `fernet:v1:` on `conversations.state`, `tms_actions.payload/response`, `encrypted_tms_credential` | **PASS** | Live Postgres query verified raw ciphertext on new & backfilled rows |
| Key rotation | Ordered keyring decrypts old key while encrypting with new key; stable `TENANT_FINGERPRINT_KEY` | **PASS** | `test_keyring_supports_rotation_without_changing_tenant_identity` |
| Duplicate writes | SHA-256 idempotency + partial unique DB index + atomic claim | **PASS** | Live Scenario K (`504` lost response) & Scenario L (concurrent `"Yes"`) |
| Negative confirmations | Explicit negatives beat affirmations; date edits invalidate prior confirmation | **PASS** | `test_explicit_negative_cannot_confirm_pending_action` |
| STOP priority | Runs before takeover & busy guards; cancels queued reminders; suppresses future replies | **PASS** | Live Scenario F verified |
| Path traversal | Evaluation report downloads enforce `Path.name` + extension allowlist + `is_relative_to` | **PASS** | Code audit `backend/app/main.py` |
| XSS | All chat/operator messages rendered via React text nodes (no `dangerouslySetInnerHTML`) | **PASS** | Code audit `frontend/src/` |
| Raw dataset hygiene | Only `.gitkeep` tracked in `datasets/` | **PASS** | `git ls-files datasets` |

## Residual Risks (Documented Honestly)
1. **Low/Medium — `SESSION_COOKIE_SECURE`:** Defaults to `false` for local HTTP (`127.0.0.1:5173`). Must be set to `true` in HTTPS production.
2. **Low — Single operations key per tenant:** One key maps to one tenant without per-operator audit user IDs / RBAC roles.
3. **Medium — Unverified official TMS:** No owner-confirmed sandbox URL or authorized credentials have been supplied. Confirm official idempotency and error schemas during the approved live verification.
4. **Low — Simulated external providers:** Outbound WhatsApp delivery, prepaid payment links, pincode serviceability (mock), and voice calls are simulated.
5. **Info — Chrome visual audit:** Deferred because Chrome DevTools remote debugging port was unavailable locally.
