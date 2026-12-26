# Requirements Traceability Matrix

TMS endpoint statuses are deliberately separate: mock verification is not live
provider verification. `VERIFIED LIVE` is used only after a real official
sandbox request and response have been observed.

| Requirement | Implementation | Evidence | Local/mock status | Official status | Remaining limitation |
|---|---|---|---|---|---|
| Bearer auth and no provider fallback | `backend/app/integrations/tms_client.py` | Unit tests assert Bearer auth and that Dellivery mode selects only `DELLIVERY_TMS_BASE_URL` | VERIFIED MOCK | BLOCKED | Owner-confirmed sandbox URL and credential are not configured |
| Tenant creation | Explicit operations provisioning route; mock route | Mock tenant/idempotency and encrypted-credential tests | VERIFIED MOCK | BLOCKED | No live tenant created; provisioning response schema and authorized credential need confirmation |
| NDR open/closed, `per_page`, `next_page`, AWB | TMS client and mock list route | Adapter pagination and mock contract tests | VERIFIED MOCK | BLOCKED | Official list response item-envelope key not retrievable |
| Shipment retrieval and timeline | `TMSClient.get_shipment/get_timeline`; operations timeline route | Mock shipment/timeline tests | VERIFIED MOCK | BLOCKED | Official response nesting/field shapes not observed |
| Reattempt | Internal `reschedule` maps to `/reattempt` with date/slot/note | Payload mapping tests; mock date validation | VERIFIED MOCK | BLOCKED | Live action and resulting status/timeline not verified |
| Address update | Internal `update_address` maps to `/address` | Payload mapping and mock test | VERIFIED MOCK | BLOCKED | Official response and serviceability response shape not observed |
| Pincode serviceability | Strict boolean `serviceable` parser; fail-closed chat path | Mock serviceability tests and malformed-response test | VERIFIED MOCK | BLOCKED | Official response field is undocumented/unretrievable; mismatch returns an error and blocks action |
| Prepaid conversion | Internal `switch_prepaid` maps to `/payment-mode` with `{"mode":"prepaid"}` | Payload mapping and mock test | VERIFIED MOCK | BLOCKED | No payment link or optional capability is assumed |
| RTO and STOP | Internal actions map to `/rto` and `/opt-out` | Payload mapping and mock test | VERIFIED MOCK | BLOCKED | Live writes not performed |
| Idempotency and retries | Durable `TMSAction` key; same key on retry; 429/5xx handling | Lost-response/retry tests | VERIFIED MOCK | BLOCKED | Provider's actual idempotency behavior not observed |
| Uncertain-action reconciliation | Read-only shipment state check; only marks complete on explicit match | Reconciliation tests | VERIFIED MOCK | BLOCKED | Official status/timeline action vocabulary is unknown; otherwise remains uncertain |
| Webhook registration/receipt | Tenant-scoped registration and callback, encrypted token/payload, duplicate hash suppression, `ndr.created` processing | Client registration and local callback tests | VERIFIED MOCK | BLOCKED | Official event envelope and delivery guarantees need confirmation; no public callback is registered |
| Mandatory evaluation endpoints | `backend/app/main.py` | Existing exact response-contract and flag-off tests | VERIFIED LOCALLY | N/A | Response shapes preserved |
| Separate runtime and migration DB URLs | `backend/app/core/config.py`, `backend/migrations/env.py` | Config tests and successful pooled/direct connection checks; migration at `4d7e9a1c6b30` | VERIFIED (Neon DB) | N/A | Free-tier limits and no uptime SLA |
| Neon PostgreSQL persistence | `backend/app/core/database.py`, `backend/migrations/env.py` | Encryption, tenant isolation, and synthetic demo persistence checks | VERIFIED (Neon DB) | N/A | Public app not deployed |
| Multilingual agent | LangGraph, rules, Gemini assist | Historical `docs/EVALUATION_REPORT.md` (300 deterministic cases; bounded 20-case live Gemini run) | VERIFIED LOCALLY (historical) | N/A | Live Gemini rerun requires credentials and cost authorization |
| Operations UI | Eight React screens + customer/admin portals | Current unit (5/5), typecheck, build, 3 route-stubbed Playwright portal tests, and `docs/screenshots/` captures | VERIFIED LOCALLY (frontend paths) | N/A | Browser tests and screenshots use route-stubbed APIs; live backend journeys depend on running Postgres/backend |
| Deployment | Dockerfiles, Compose, Nginx proxy, `render.yaml`, Vercel Edge proxy and retained Cloudflare Pages Functions | Render demo Blueprint and Vercel/Cloudflare proxies prepared; Vercel is selected, no hosted deployment | IMPLEMENTED BUT UNVERIFIED | BLOCKED | Hosted provider configuration/URLs were not accessed or verified |
| Customer identity and ownership | `/api/customer/auth/*`, `/api/customer/shipments`, `/api/customer/conversations/*`; `customers` table and shipment ownership | Live checks used two independent customer accounts; each received only assigned shipments and cross-customer conversation lookup returned 404 | VERIFIED LOCALLY (Neon test data) | N/A | Need repeat against isolated acceptance DB before release; public demo is separately blocked for shared ops tenant |
| Synthetic seed accounts | `backend/scripts/seed_demo.py` | Idempotent seed created 100 shipments, 20 accounts, 5 brands; credentials intentionally documented for local testing | VERIFIED LOCALLY | N/A | Seeded sample accounts are not production identities |
| Customer password handling | `backend/app/core/customer_auth.py` | Password hashes upgraded to PBKDF2 on successful legacy login; dedicated tests | VERIFIED LOCALLY | N/A | Add production-grade login rate limiting before internet exposure |

## Current contract boundaries

- The adapter is implemented from the user-supplied endpoint contract. The
  owner-confirmed base URL and authorized credentials have not been supplied
  for live verification.
- NDR responses are validated for an `items` array and `next_page`; pincode
  responses are validated for a boolean `serviceable`; shipment timeline
  responses are validated as an array. These assumptions are explicit and
  fail visibly if the provider returns a different envelope.
- Valid `ndr.created` webhook deliveries are encrypted, deduplicated, and
  processed using a tenant-scoped shipment lookup; other event types remain
  `awaiting_contract_validation`. Official event delivery guarantees remain
  unverified.
- Existing `/api/eval/conversations` and
  `/api/eval/conversations/{id}/messages` request/response contracts are
  unchanged.
- Latest complete test and live-provider observations are recorded in
  [TESTING.md](TESTING.md) and [OFFICIAL_TMS_VERIFICATION.md](OFFICIAL_TMS_VERIFICATION.md).
