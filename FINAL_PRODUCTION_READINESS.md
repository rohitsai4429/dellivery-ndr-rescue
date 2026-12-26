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
- **Free demo hosting:** **CONFIGURATION PREPARED, NOT DEPLOYED.**
  `render.competition-demo.yaml` defines one Render Free web service; its mock
  adapter runs in-process and uses synthetic-only records. It declares no
  Render database, private service, disk, or paid plan. No Neon or Vercel
  project has been created or verified. Free quotas,
  sleeping/cold starts, Neon's short restore window, and lack of an uptime SLA
  prevent a production availability promise.
- **Vercel Hobby eligibility:** **OWNER CONFIRMATION REQUIRED.** Hobby terms
  restrict use to personal or non-commercial projects. If this competition
  demo is commercial/business use, do not deploy it on Hobby. Use synthetic
  data only; the Hobby terms allow submitted content to be used for AI/model
  training.
- **Customer OTP:** **BLOCKED ON RENDER FREE.** The current email OTP sender
  uses SMTP, but Render Free blocks outbound SMTP ports 25, 465, and 587.
  `OTP_MAILER_URL` is not implemented. Auth remains enabled and fails closed;
  customer OTP will not work until an owner approves a genuinely free HTTPS
  email integration.

## Tests and checks

Latest local validation is recorded in
[RELEASE_EXECUTION_REPORT.md](RELEASE_EXECUTION_REPORT.md): backend **154
passed, 4 external tests deselected**, Ruff passed, Alembic head
`d8e4f1a6b2c9`, frontend unit/E2E/typecheck/lint/build passed, and the backend
image build plus production-configured in-process mock check passed. The four
external AI tests were not run to avoid third-party requests. No official
TMS/AI API calls, hosted probes, production DB changes, deployments, or
publishes were made.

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
  sender authorization, and an approved free HTTPS email provider/integration
  (not implemented in the current repository).
- **Core:** `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `SESSION_SECRET`,
  `OPERATIONS_TENANT_KEYS`, `TENANT_FINGERPRINT_KEY`,
  `EVALUATION_CREDENTIAL_ENCRYPTION_KEY` or
  `EVALUATION_CREDENTIAL_ENCRYPTION_KEYS`, `CORS_ORIGINS`.
- **Hosting:** verified Vercel domain/project, Render service/hostname/plan,
  Neon project/plan and authorized secret-store access.

## Later deployment sequence

After owner approval and the recovery gate: configure the free plans and
protected values in the provider dashboards; run an approved migration from a
trusted operator environment only after backup/restore verification; deploy
Render and Vercel; verify health/readiness, proxy connectivity, simulated
disclosures, and tenant isolation. Do not enable live Dellivery or AI in this
demo. Exact steps are in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md).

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
3. Neon Free recovery capabilities are limited (up to six hours of change
   history and no scheduled backups); owner must verify they satisfy the
   required backup/restore gate or stop deployment.
4. Actual Vercel/Render project, domains, environment values, cookie/CORS
   behavior, trusted proxy chain and host health.
5. Owner-approved, serialized migration from a trusted operator environment;
   the application deliberately does not migrate on startup.
6. Business decision on shared tenant operations keys versus separate
   administrator/manager RBAC, plus operator audit attribution.
7. A free HTTPS email integration is needed for customer OTP; Render Free
   blocks SMTP and the existing `OTP_MAILER_URL` setting is unused. Also
   resolve central monitoring/alerts, incident response ownership, sensitive-data
   retention, OTP abuse controls, and hosted concurrent-session acceptance.
8. Vercel Hobby eligibility and Render no-billing configuration must be
   confirmed before any hosted deployment.

No deployment was performed. Wait for explicit deployment approval after these
blockers are resolved.
