# Release Execution Report

**Status:** Free demo architecture and local validation are prepared. No hosted
deployment, production database migration, production-resource change, or live
Dellivery TMS request has been performed.

## Architecture and security

- The competition demo Blueprint selects exactly one Render Free Docker web
  service. Mock TMS is embedded in FastAPI through an in-process ASGI
  transport; synthetic-only initialization prevents local/private datasets
  from being loaded. No Render database, private service, persistent disk, or
  mock-service URL is configured.
- The production mock gate requires the explicit demo, in-process, and
  synthetic-only settings. Dellivery remains a separate provider; invalid
  provider settings fail startup, and Dellivery failures do not fall back to
  mock.
- Existing authentication, tenant isolation, authorization, rate limiting,
  request validation, encryption, and audit paths remain enabled. The demo
  UI continues to show `DEMO MODE — SIMULATED TMS DATA` and simulated
  shipment/action language; simulated operations are not carrier updates.
- Vercel reads `API_BACKEND_ORIGIN` server-side, requires a bare HTTPS origin,
  and proxies API, health, and readiness routes. No backend URL is hardcoded
  and no secret is configured as a `VITE_*` value.
- The exact free configuration and dashboard steps are in
  [DEPLOYMENT_GUIDE.md](./DEPLOYMENT_GUIDE.md). `render.yaml` remains the
  separate live Dellivery configuration.

## Local verification

- Backend: **154 passed, 4 external tests deselected** with
  `pytest -q -m "not external"`. The integration tests used a disposable local
  PostgreSQL container and a local Mock TMS process; the four tests marked
  external were not run to avoid third-party calls.
- Backend Ruff passed for `app`, `migrations`, `mock_tms`, and `tests`.
- A disposable local PostgreSQL database was migrated for tests only.
  `alembic current` and `alembic heads` both report
  `d8e4f1a6b2c9 (head)`. No production database was accessed or migrated.
- Frontend unit tests: **10 passed**; Playwright E2E: **3 passed**; typecheck,
  lint, and production build passed. E2E emitted expected Vite proxy
  connection-refused logs for backend routes not stubbed by those tests.
  Production build emitted existing Rollup annotation warnings in Zod.
- Local backend Docker image build passed with the root Docker context and
  included `mock_tms`. A production-configured container run validated the
  in-process synthetic adapter without syncing development dependencies.
- Render YAML assertions confirmed exactly one Free web service, no database,
  private service, disk, or `TMS_MOCK_URL`, and explicit in-process
  synthetic-only settings. Vercel JSON and API/health/readiness proxy routes
  parsed and validated.

## $0 limitations and owner decisions

- Vercel Hobby terms restrict use to personal or non-commercial projects. The
  owner must establish that this competition use is eligible before selecting
  Hobby. If it is commercial/business use, the requested Vercel Hobby target
  is not allowed, and a compliant free substitute has not been verified.
- Vercel Hobby terms permit submitted content to be used for AI/model
  training. Use synthetic demo data only; do not enter real customer PII or
  confidential operational data.
- Render Free blocks outbound SMTP on ports 25, 465, and 587. This backend's
  OTP flow has no implemented HTTPS mail-provider client; customer email OTP
  will fail closed until an approved, genuinely free HTTPS mail integration
  exists. Do not weaken authentication to bypass this.
- Render Free can sleep, has limited compute/hours, and uses an ephemeral
  filesystem. Neon Free has bounded compute, storage, and egress, limited
  change history, no scheduled backups, and no uptime SLA. These tiers do not
  provide a production uptime or recovery guarantee.
- Neon schema migration remains blocked on the owner's verified backup/
  restore procedure and explicit approval. The migration head is
  `d8e4f1a6b2c9`; only an isolated local test database was migrated here.

## Deployment and remote verification

No Render or Vercel service was created or changed. No hosted URLs are
available or verified. The backend `/ready` contract returns `status`,
`database`, `tms_mode`, and `tms_provider`; the Vercel proxy must return those
same backend responses. Hosting, health checks, and browser-to-backend
connectivity remain unverified.

Base commit: `70d130f266590279d34e917276ec2b8b25c40334`. The validation above
was run against the pending changes based on this commit. No remote CI result
is claimed here; verify GitHub Actions against the exact pushed commit before
any hosted deployment.

## Production migration gate — not executed

Do not run a production migration until the owner has verified a current
backup by restoring it to an isolated target and has documented approval. Use
Neon's direct/unpooled URL only for that separately approved operation; use
the pooled URL for runtime. Do not run `alembic upgrade`, `stamp`, or a restore
as part of demo preparation. After an approved migration, verify both
`alembic current` and `alembic heads` report `d8e4f1a6b2c9`.
