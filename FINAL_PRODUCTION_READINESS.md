# Final Production Readiness

**Overall status: NOT READY. Do not deploy.**

## Status summary

- **Official TMS:** **BLOCKED for live use.** The Dellivery adapter is
  implemented against the supplied contract and mock-tested, but the
  owner-confirmed sandbox URL, authorized credentials, response schemas, and
  official behavior have not been verified. No live TMS request was made.
- **AI providers:** **PARTIALLY PREPARED, LIVE UNVERIFIED.** Google and Groq
  model IDs exist in current provider catalogs. Local fallback and output cap
  are covered by tests; no billable provider request, account quota, billing
  budget, or production credential check was made. Render config keeps live
  LLM disabled.
- **Security:** **NOT READY.** Source has password hashing, OTP, signed
  sessions, tenant/customer filters, encrypted sensitive state, exact CORS,
  and shared PostgreSQL login limiting. Remaining concerns include no
  per-person admin/manager RBAC, unverified trusted proxy/client-IP behavior,
  no verified centralized audit/alerting or incident process, and no approved
  sensitive-data retention policy.
- **Database/recovery:** **LOCAL CHECKS PASS; HOSTED RECOVERY UNVERIFIED.**
  Clean migration and isolated local restore evidence exist. Neon PITR/backup
  retention, recovery permissions, recovery duration, and approved RPO/RTO are
  unknown.
- **Hosting:** **CONFIGURATION PREPARED, HOSTED SERVICES UNVERIFIED.** Render
  Blueprint selects Dellivery with mock mode disabled and leaves live AI off.
  The TMS base URL remains owner-supplied; the backend container does not
  migrate on startup. Render Free requires an approved serialized one-off
  migration procedure. Vercel/Render ownership and hosted behavior are
  unverified.

## Tests and checks

Latest local validation for the current integration changes:

- `uv run ruff check app ../mock_tms tests`: **passed**.
- `uv run pytest -q -m "not integration and not external"`: **141 passed,
  7 deselected**. Deselected tests are not counted as passes.
- Frontend `npm ci`: **passed**, 0 vulnerabilities reported; typecheck and
  lint: **passed**; Vitest: **5 passed**; production build: **passed** with
  two existing Zod/Rollup annotation warnings.
- Focused TMS reliability, provisioning, registry, webhook, and verification
  runner tests: **33 passed**.
- No external AI/TMS API calls, hosted service probes, production DB changes,
  deployments, or publishes.

Earlier checkpoint evidence in `RELEASE_READINESS.md` records separate local
database, restore, and service checks. Those results are historical and are
not included in the current test counts.

## Required external inputs (names only)

- **TMS:** owner-confirmed `DELLIVERY_TMS_BASE_URL`, authorized
  `DELLIVERY_TMS_PROVISIONING_API_KEY`, authorized sandbox tenant key for a
  smoke test, confirmation of provisioning/action response schemas and
  webhook event/delivery behavior, and callback registration permission.
- **AI:** `GOOGLE_API_KEY`, `GROQ_API_KEY`, approved model access and account
  spend/quota controls.
- **Customer auth/email:** `GOOGLE_CLIENT_ID`, `OTP_HMAC_SECRET`,
  `SMTP_USERNAME`, `SMTP_PASSWORD`, sender authorization.
- **Core:** `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `SESSION_SECRET`,
  `OPERATIONS_TENANT_KEYS`, `TENANT_FINGERPRINT_KEY`,
  `EVALUATION_CREDENTIAL_ENCRYPTION_KEY` or
  `EVALUATION_CREDENTIAL_ENCRYPTION_KEYS`, `CORS_ORIGINS`.
- **Hosting:** verified Vercel domain/project, Render service/hostname/plan,
  Neon project/plan and authorized secret-store access.

## Later deployment sequence

Only after explicit owner approval and blocker closure: (1) verify approved
backup/PITR checkpoint; (2) set secrets and final origins in provider
dashboards; (3) run one serialized, backward-compatible migration; (4) deploy
Render backend and verify health/readiness; (5) deploy Vercel frontend and
verify cookie/API routing; (6) run local/hosted acceptance and tenant-isolation
checks; (7) enable official TMS/live AI only after their individual gates;
(8) monitor and record release evidence. Exact preparation details are in
`PRODUCTION_DEPLOYMENT_GUIDE.md`.

## Rollback

Roll Render/Vercel applications back to their previous known-good deployment
using provider controls; keep the database untouched for application-only
rollback. For data recovery, restore to a new isolated database, validate
tenant counts, encryption-key availability and acceptance tests, then request
a separate owner-approved traffic switch. Do not run a destructive Alembic
downgrade or overwrite the live database as routine rollback.

## Unresolved blockers

1. Official TMS identity, authoritative docs, authorized sandbox, schemas,
   security, rate-limit, webhook, idempotency and cost verification.
2. AI account credentials/permissions/quotas/spending controls and approved
   bounded live tests.
3. Neon backup/PITR plan, backup schedule, isolated restore with Neon, and
   business-approved/ measured RPO and RTO.
4. Actual Vercel/Render project, domains, environment values, cookie/CORS
   behavior, trusted proxy chain and host health.
5. Owner-approved, serialized one-off migration procedure for the current
   Render Free plan; the application deliberately does not migrate on startup.
6. Business decision on shared tenant operations keys versus separate
   administrator/manager RBAC, plus operator audit attribution.
7. Central monitoring/alerts, incident response ownership, sensitive-data
   retention, OTP abuse controls, and hosted concurrent-session acceptance.
8. Full test/build/typecheck/lint rerun after the current code and test
   changes.

No deployment was performed. Wait for explicit deployment approval after these
blockers are resolved.
