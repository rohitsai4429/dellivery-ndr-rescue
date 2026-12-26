# Release readiness audit

**Decision: NOT READY for production deployment.** Technical local checks pass;
official TMS and hosted environment verification remain blockers. Nothing was
deployed or changed in hosted infrastructure.

## Current verification evidence

- Backend suite: `pytest -q -m "not external"` — **132 passed, 4 deselected**.
  The four deselected tests are the external Gemini integration cases in
  `backend/tests/test_llm_live.py`. They call a third-party service and were
  not run because they may incur cost. `GOOGLE_API_KEY` is configured locally;
  its value was not displayed.
- Local database and mock-TMS integration tests: **3 passed**. The tests cover
  PostgreSQL connectivity, TMS pagination against the local mock, and the
  PostgreSQL shared limiter across two independent child processes.
- Of the six tests previously deselected, the PostgreSQL connection and local
  mock-TMS pagination tests now pass; the remaining four call Gemini and remain
  intentionally unrun.
- Backend Ruff: `ruff check app migrations tests` — **passed**. The 26 prior
  findings were all import/style modernization rules in seven historical
  migration files. They are now narrowly ignored by exact filename in
  `backend/pyproject.toml`; application code and new migrations remain fully
  linted. No historical migrations were rewritten.
- Frontend unit tests: **5 passed**. Typecheck and lint passed. Production build
  passed; route-level code splitting reduced the largest JavaScript chunk to
  **391.14 kB** (entry chunk 265.05 kB). The previous monolithic bundle was
  approximately 915 kB.
- `npm audit`: **0 vulnerabilities** across the dependency tree. Build still
  emits two harmless Rollup warnings about Zod package purity annotations;
  Recharts 2.x emits an npm deprecation notice. No major dependency upgrade was
  made.
- Render YAML and Vercel JSON parse successfully. Render service name implies
  `dellivery-ndr-rescue.onrender.com`; DNS resolves. The host was not sent an
  HTTP request because this audit does not need to wake or alter hosted
  services. Vercel project ownership and deployment domain are not verified.
- Local CORS test: configured origin preflight returned 200 and reflected the
  configured origin; an unconfigured origin returned 400 and was not reflected.
  The local development cookie setting is `false`; the Render Blueprint sets
  `SESSION_COOKIE_SECURE=true` and `SESSION_TTL_HOURS=12`. Hosted cookie
  behavior remains unverified.
- Updated local FastAPI `/health` and `/ready` both returned 200 from two
  separate local processes; `/ready` reported PostgreSQL connected and mock
  TMS mode. The local mock `/health` returned healthy.

## PostgreSQL backup and restore

- PostgreSQL 16.16 source database: **16 public tables, 14 foreign keys, 23
  customers, 147 shipments, 197 conversations, and 6 customer chat messages**.
- The existing 242,786-byte custom-format backup was restored to an isolated
  temporary database, `dellivery_restore_check_20261226`. It was never restored
  over the source database.
- Counts, table count, foreign-key count, and Alembic head matched after
  applying the current migration to the restored copy: **all values matched**;
  both databases are at `f7a1c9d2e4b6`. The restore copy remains isolated for
  review. No source data was deleted or overwritten.
- This verifies the local archive and restore procedure. Hosted provider backup
  retention, access, and recovery timing remain unverified.

## Shared login rate limiting

- Login failures are stored as keyed hashes in PostgreSQL, not process memory.
  PostgreSQL transaction advisory locks serialize checks per rate-limit key;
  expired attempts are pruned and successful authentication clears that key.
- Limits and responses remain **10 failed attempts per 60-second sliding
  window**, then HTTP 429 with `Retry-After`.
- Integration test launched two independent backend Python processes. Across
  12 shared-key attempts from those concurrent processes, exactly 10 were permitted and 2
  denied; clearing after success permitted the next attempt.
- Actual HTTP verification used two local FastAPI processes: the first 10
  invalid logins returned 401 across both ports; the 11th returned 429 with
  `Retry-After: 60`. The probe bucket was cleared afterwards.

## Production configuration and security review

- Render Blueprint: mock TMS service and backend, `/health` for mock health,
  `/ready` for backend database readiness, internal mock `hostport` wiring,
  migrations at startup, demo and eval endpoints disabled, secure session
  cookies enabled. OTP and SMTP settings are declared as required environment
  entries. The Blueprint remains on Render Free, which is not a production
  availability guarantee.
- Vercel rewrites `/api/*`, `/health`, and `/ready` to the expected Render
  hostname before the SPA fallback. The browser uses relative API paths, so
  requests and cookies stay on the frontend origin. The live Vercel project
  and custom domain are not available for verification.
- CORS is credentialed with exact configured origins, not `*`. Session cookies
  are HttpOnly and SameSite=Lax; production Secure is enabled in Render config.
  Session signing and tenant/encryption keys are environment-provided; no
  values were printed or added to the repository.
- Database engine uses `pool_pre_ping=True`; default SQLAlchemy async pool
  limits remain un-tuned for a hosted database because no hosted plan or
  instance count is verified.

## Remaining release blockers

1. **Official TMS remains BLOCKED** until provider endpoint, credential scope,
   contract, webhook behavior, and tenant isolation pass authorized sandbox
   verification. The prepared hosted path is mock-only.
2. No verified hosted Render service configuration, Vercel project/domain,
   production database migration state, or live production cookie/CORS check
   exists. The DNS-resolving hostname is an expected name, not proof that the
   intended service is configured there.
3. Render Free does not establish production uptime or always-on availability.
   Select an appropriate plan and confirm capacity before any production
   availability commitment.
4. External Gemini tests were not run because they call a billable third-party
   service. They need an approved, bounded run before claiming live provider
   readiness.
5. `FINAL_SMOKE_TEST.md` remains unrun against an approved hosted target.

## Changed technical files

- `backend/app/core/login_limiter.py`
- `backend/app/main.py`
- `backend/migrations/versions/f7a1c9d2e4b6_add_shared_login_rate_limits.py`
- `backend/tests/test_login_limiter.py`
- `backend/tests/test_login_limiter_integration.py`
- `backend/pyproject.toml`
- `backend/tests/test_conversation_safety.py` (date-independent fixture)
- `frontend/src/App.tsx` (route-level code splitting)
- `render.yaml`
