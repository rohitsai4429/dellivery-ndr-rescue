# Submission Checklist — India AI Open 2026 Round 2

- **Submission Deadline:** December 27, 2026, 11:59 PM IST
- **Public Uptime Requirement:** Keep deployed application online until January 31, 2027

## Checklist

- [x] M1 Discovery & Scoping document (`docs/discovery.md`, ≤ 2 pages)
- [x] M2 Reliable TMS client (pagination, 30/min rate limit, retry/backoff/jitter, Retry-After, idempotency, uncertain reconciliation)
- [x] Local Mock TMS with 2,000 reported seed records, per-tenant isolation, deterministic failure & lost-response injection (seed provenance not inspected; deployment image is synthetic-only)
- [x] M3 Compiled LangGraph multilingual agent (English, Hinglish, Hindi native script, Tamil native script) + Gemini 3.5 Flash Lite integration & safe fallback
- [x] M4 Persistent idempotent write-back & PII-safe shipment timeline
- [x] M5 Complete 8-screen React/TypeScript Operations Console with real backend APIs
- [x] M6 Safety & privacy (PII masking, STOP priority, Fernet encryption at rest, keyring rotation, HttpOnly cookie auth, tenant isolation)
- [x] G1 Full 300-conversation deterministic evaluation (300/300 outcomes, 370/370 fields, 70/70 safety) + bounded live Gemini run (20/20 outcomes, 23/23 fields; current report in `docs/EVALUATION_REPORT.md`)
- [x] G2 Tenant-scoped brand settings (tone, languages, allowed actions, reminder interval) enforced in backend + UI
- [x] Bonus: Pincode serviceability check (format + provider lookup; mock clearly labeled)
- [x] Bonus: Outbound voice escalation adapter (simulated, duplicate-guarded, opt-out & reminder gated; clearly labeled)
- [x] Provision Neon Free PostgreSQL 16 in Singapore; apply migrations through `4d7e9a1c6b30`; verify pooled/direct connections, encrypted persistence, and tenant isolation
- [x] Create a Neon recovery snapshot after migration and synthetic demo seeding
- [x] Deterministic backend tests passing (102 passed) + Ruff passing; local mock integration test passed when the mock was running
- [x] Frontend TypeScript check, Vitest unit tests (5 passed), 2 route-stubbed Playwright tests, and production Vite build passing
- [x] CI/CD workflow (`.github/workflows/ci.yml`), Dockerfiles, and `docker-compose.yml` created
- [x] Raw datasets excluded from Git (`git ls-files datasets` contains only `.gitkeep`)
- [x] No secrets committed to repository
- [x] Walkthrough notes, 40+ Q&A, demo script, security audit, and traceability matrix completed
- [ ] **External Blocker:** Obtain the owner-confirmed `DELLIVERY_TMS_BASE_URL` and authorized credentials, then run the approved official sandbox verification
- [ ] **External Blocker:** Confirm the official webhook event schema and delivery guarantees; only validated `ndr.created` events are processed
- [x] Prepare Singapore Render Free backend/mock Blueprint and Cloudflare Pages Functions proxy; exclude secrets/private dataset from Git/build context
- [ ] **External Blocker:** Obtain Cloudflare Pages, Render, Neon, and Brevo account access; configure only free plans, deploy the public services, and verify actual URLs/connectivity in an incognito browser. Neon/Render/Cloudflare/Brevo Free quotas and Render sleep mean uninterrupted uptime through January 31 is not guaranteed at `$0/month`.
- [ ] **Manual Action:** Verify deployed public URL in incognito browser and submit competition entry before Dec 27, 2026 11:59 PM IST
