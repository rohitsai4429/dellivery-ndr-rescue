# Release readiness audit

> Historical evidence only. The current deployment target and status are
> maintained in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) and
> [RELEASE_EXECUTION_REPORT.md](RELEASE_EXECUTION_REPORT.md); those documents
> supersede the earlier Vercel/SMTP configuration described below.

**Decision: NOT READY for production deployment.** Technical local checks pass;
official TMS and hosted environment verification remain blockers. Nothing was
deployed or changed in hosted infrastructure.

## Latest Dellivery integration validation (2026-12-26)

- Backend Ruff: `uv run ruff check app ../mock_tms tests` — **passed**.
- Deterministic backend suite: `uv run pytest -q -m "not integration and not external"`
  — **141 passed, 7 deselected**.
- Focused TMS tests — **33 passed**.
- Frontend: `npm ci`, typecheck, lint, 5 unit tests, and production build all
  passed. The build emitted two Zod/Rollup annotation warnings.
- No live TMS/AI request, deployment, hosted-service probe, or production
  database change was made. The owner-confirmed TMS base URL and credentials
  remain unavailable.

## Current verification evidence

### Earlier follow-up review from checkpoint `daa7ff1` (2026-12-26)

- Inspected current official provider documentation without making provider
  API calls. Google currently lists `gemini-3.5-flash-lite`; Groq currently
  lists `openai/gpt-oss-120b`. This verifies catalog presence only, not the
  project's credentials, account permissions, quotas, billing, or live
  behavior.
- Added bounded `LLM_MAX_OUTPUT_TOKENS` (default `512`, valid 1–8192) to both
  provider requests. Updated fallback and provider request regression suite:
  **17 passed**. No external provider calls were made.
- Final safe backend run:
  `python -m pytest -q -m "not integration and not external"` — **132 passed,
  7 deselected**. The 7 include external provider tests and database/service
  integration tests; they are not represented as having passed.
- Full Ruff run: **passed**. The PostgreSQL two-process shared login limiter
  test was separately run against `dellivery_release_clean_20261226` —
  **1 passed**.
- Frontend Vitest: **5 passed**; typecheck: **passed**; lint (`tsc --noEmit`):
  **passed**; production build: **passed**. Build emitted two Zod/Rollup
  annotation warnings. Vercel JSON and Render YAML parse successfully.
- Empty local PostgreSQL migration: **16 tables, 14 foreign keys**, head
  `f7a1c9d2e4b6`; no working or production database was used for that check.
- Corrected the official TMS evidence and security/AI documentation. The
  Dellivery adapter is based on the contract supplied for this project, but
  no owner-confirmed base URL or authorized credentials were available for a
  live request. The TMS remains **BLOCKED for live use**.
- No deployment, hosted-service, production-database, or billable API action
  was performed.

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
- Render YAML and Vercel configuration parse successfully. Render service
  ownership and deployment domains have not been verified; any DNS resolution
  for a name derived from a service label is not evidence of deployment.
  Vercel project ownership and deployment domain are also not verified.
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

- Live Render Blueprint: backend selects Dellivery with mock mode off and
  secure session cookies. The separate competition-demo Blueprint is free-only:
  one Render Free backend with in-process synthetic Mock TMS; no extra private
  service, database, or disk. It is not an always-on production availability
  guarantee.
- Render Free blocks outbound SMTP; customer OTP remains fail-closed until an
  approved free HTTPS mail integration is implemented. No auth check is
  disabled to bypass this.
- Vercel routes `/api/*`, `/health`, and `/ready` through a serverless proxy
  before the SPA fallback. The proxy reads its HTTPS backend origin from
  `API_BACKEND_ORIGIN`; the browser uses relative API paths, so requests and
  cookies stay on the frontend origin. The live Vercel project and custom
  domain are not available for verification.
- CORS is credentialed with exact configured origins, not `*`. Session cookies
  are HttpOnly and SameSite=Lax; production Secure is enabled in Render config.
  Session signing and tenant/encryption keys are environment-provided; no
  values were printed or added to the repository.
- Database engine uses `pool_pre_ping=True`; default SQLAlchemy async pool
  limits remain un-tuned for a hosted database because no hosted plan or
  instance count is verified.

## Remaining release blockers

1. **Official TMS live verification remains BLOCKED** until the owner supplies
   the confirmed base URL and credentials and approves sandbox verification
   of response schemas, idempotency, webhook behavior, and tenant isolation.
2. No verified hosted Render service configuration, Vercel project/domain,
   production database migration state, or live production cookie/CORS check
   exists. The DNS-resolving hostname is an expected name, not proof that the
   intended service is configured there.
3. Render/Neon/Vercel Free limits do not establish production uptime or
   always-on availability. Honor quotas and cold starts; do not upgrade for
   this $0 demo.
4. External Gemini tests were not run because they call a billable third-party
   service. They need an approved, bounded run before claiming live provider
   readiness.
5. `FINAL_SMOKE_TEST.md` remains unrun against an approved hosted target.
6. The Render Blueprint selects Dellivery with mock mode off and disables live
   LLM requests. The official TMS base URL/credentials and approved AI
   provider billing/quota configuration must be supplied and verified before
   enabling either production integration.
7. The login limiter keys operations attempts using the ASGI client address.
   Reverse-proxy forwarding and trusted-proxy behavior for the Render runtime
   have not been verified; confirm the platform's proxy chain before relying
   on per-client-IP operations throttling in production.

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
