# Production Acceptance Tests

Use isolated test tenants and synthetic records. Capture sanitized API status,
correlation IDs, tenant-scoped database counts, and pass/fail evidence. Never
include OTPs, credentials, raw customer PII, or provider secrets in reports.

## Evidence classes

- **Local deterministic:** unit/component tests and local mock TMS. Does not
  prove hosted services or official TMS behavior.
- **Local PostgreSQL integration:** run against a named disposable database,
  never a production URL.
- **Official sandbox:** requires authoritative TMS docs, account permissions,
  billable-call check, and explicit authorization. Not run in this review.
- **Hosted acceptance:** requires deployment approval and actual Cloudflare
  Pages, Render, Neon, and (for OTP) Brevo project access. Not run in this
  review.

## Test matrix

| Scenario | Test | Evidence status |
|---|---|---|
| New customer registration and OTP login | Register, deliver OTP through configured Brevo HTTPS API, verify, refresh and restart; ensure one account and verified state persists. | Mocked API tests only; actual Free-plan access, sender, and delivery require owner setup. |
| Google OAuth | Invalid audience/issuer rejected; verified Google identity and account-link confirmation tested. | Source reviewed; client ID and hosted OAuth origins unverified. |
| Admin customer management | Customer appears without shipments; assign customer and read correct shipment count. | Local route/UI tests from prior checkpoint; hosted acceptance pending. |
| Shipment assignment | Assign five synthetic shipments to one customer and verify tenant/customer foreign keys and portal list. | Local mock flow covered; official TMS not covered. |
| Conversation synchronization | Customer/admin send each direction; refresh and restart; preserve ordering and ownership. | Local UI/API checks from prior checkpoint; hosted concurrency pending. |
| AI language behavior | English, Hindi, Hinglish, Tamil intent and customer-language response paths. | Mocked/deterministic local suite; no new provider call. |
| Provider malformed output/outage | Malformed schema, 429/5xx/timeout, both providers failing, deterministic fallback. | Mocked LLM fallback suite; no live provider evidence. |
| Human takeover/resumption | Human takeover blocks AI; explicit operator resume restores automated processing. | Existing local conversation tests; hosted run pending. |
| STOP enforcement | STOP is processed before LLM/actions, persists opt-out and suppresses later automated sends. | Local safety tests; no external messaging adapter proof. |
| Official TMS read/write | Retrieval, each action, pagination, errors, idempotency and state reconciliation. | **BLOCKED**; needs vendor docs and authorized sandbox. |
| Webhook processing | Callback token validation, duplicate delivery, retry after provider lookup failure, and unknown event quarantine. | Local tests cover implemented behavior; official event schema and delivery guarantees remain unverified. No signature format is assumed. |
| Tenant isolation | A second tenant cannot list/read/change first tenant's customer, shipment, chat, or webhook event. | Local route/schema tests; official TMS tenant semantics and hosted Neon test pending. |
| Database migration/recovery | Clean migration; backup restore to isolated DB; compare schema/counts and encrypted data. | Local clean migration and prior local restore evidence recorded in `PRODUCTION_DATABASE_RECOVERY.md`; Neon PITR pending. |
| Multiple backend instances | Shared login limit; duplicate webhook/work scheduling; provider and pool behavior. | Two-process limiter test previously evidenced; repeat on isolated DB; hosted replica test pending. |
| Concurrent customer sessions | Parallel login/OTP/chat/assignment and idempotent writes. | Not evidenced in this turn; add to pre-release hosted acceptance. |

## Execution gates

Run the local command set in `PRODUCTION_DEPLOYMENT_GUIDE.md` first. Then run
official sandbox and hosted rows only after the stated authorization and
deployment gates. Record which class each result belongs to; do not promote
mock results to official or hosted evidence.
