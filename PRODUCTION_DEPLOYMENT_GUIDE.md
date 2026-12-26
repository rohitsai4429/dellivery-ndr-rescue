# Production Deployment Guide (Preparation Only)

**Do not execute this sequence until the owner approves deployment.** The
current application is not production ready; this guide is a gated plan.

## Preconditions

- Close the blockers in [FINAL_PRODUCTION_READINESS.md](FINAL_PRODUCTION_READINESS.md).
- Confirm the actual Vercel project/domain and Render service/hostname in the
  relevant owner accounts. The Vercel Function requires the verified Render
  origin through Vercel's `API_BACKEND_ORIGIN`; no backend URL is hardcoded.
- Follow the **free-only** Render/Vercel/Neon setup in
  [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md). The demo Blueprint creates one
  Render Free web service; Mock TMS runs in that FastAPI process and uses
  synthetic-only data. It does not create a private service, disk, or Render
  database. `render.yaml` remains the separate live Dellivery configuration.
- Configure Vercel `VITE_COMPETITION_DEMO_MODE=true` and set server-side
  `API_BACKEND_ORIGIN` to the actual HTTPS origin shown in the Render
  dashboard. The supported `frontend/vercel.json` config routes through
  `frontend/api/proxy/[...path].ts`, which validates the origin at runtime.
- The production mock exception additionally requires
  `TMS_MOCK_IN_PROCESS=true` and `MOCK_TMS_SYNTHETIC_ONLY=true`, alongside
  `ALLOW_PRODUCTION_MOCK_TMS=true`, `TMS_PROVIDER=mock`, `TMS_USE_MOCK=true`,
  and `ENABLE_DEMO_MODE=true`. It does not change authentication, tenant
  isolation, authorization, validation, rate limiting, secure cookies, or
  audit/event logging.
- Supply the TMS-owner-confirmed `DELLIVERY_TMS_BASE_URL` and
  `DELLIVERY_TMS_PROVISIONING_API_KEY`; complete authorized sandbox contract
  tests. The hostname and official response/webhook schemas are not yet
  verified, so no live TMS claim is made.
- Use Neon Free only and keep compute, storage, and egress within allowances.
  Configure its pooled runtime URL as `DATABASE_URL` and direct migration URL
  as `DATABASE_URL_UNPOOLED`.
- Render Free has no one-off job/SSH access and sleeps when idle. Customer
  email OTP is blocked because Render Free blocks outbound SMTP and this repo
  does not implement its configured HTTP mailer setting. Do not weaken auth;
  resolve only with an owner-approved free HTTPS email integration.
- Do not run a migration until the owner-approved backup/restore check and
  explicit approval are satisfied. Migrations are never run at app startup.
- Live AI stays disabled; no model credentials or billable provider calls are
  part of the free demo.

## Proposed release sequence

1. Review the exact commit and clean working tree; build artifacts from the
   approved commit.
2. Verify/rotate secrets and configure the names in
   [PRODUCTION_ENVIRONMENT_CHECKLIST.md](PRODUCTION_ENVIRONMENT_CHECKLIST.md)
   using provider secret stores only.
3. Verify a Neon recovery point and isolated restore using the provider's
   approved procedure. Neon Free's history is limited; if it is inadequate
   for the required recovery guarantee, stop rather than upgrade.
4. After explicit owner approval only, run the migration once from a trusted
   operator environment against `DATABASE_URL_UNPOOLED`; verify Alembic head.
   The production/demo application does not migrate at startup.
5. Deploy the single Free backend service; verify `/health`, `/ready`, Neon
   connectivity, expected Mock TMS mode, and sanitized logs.
6. Deploy the Vercel Hobby frontend; verify proxy rewrites and cookie flow
   on the actual approved domain.
7. Execute the full acceptance suite in
   [PRODUCTION_ACCEPTANCE_TESTS.md](PRODUCTION_ACCEPTANCE_TESTS.md), including
   official sandbox checks separately from local checks.
8. Keep this release in explicit simulated mode. `render.yaml` selects
   Dellivery with mock off and is not the competition demo.
9. Monitor errors, health, provider fallback, queue/scheduler status, and
   database saturation through the approved monitoring system.

## Commands to run only after approval

From the repository root, local checks:

```powershell
cd backend
uv sync --locked
uv run --locked pytest -q -m "not integration and not external"
uv run --locked ruff check app migrations tests
cd ../frontend
npm ci
npm run test -- --run
npm run typecheck
npm run lint
npm run build
```

Run PostgreSQL integration tests only after setting both database URL
variables to a named disposable local database or isolated Neon branch. Do
not use the production URL for integration tests.

The actual deployment command depends on the owner's authenticated Render and
Vercel projects. No `render deploy`, `vercel --prod`, DNS change, or hosted
service command is authorized by this preparation task.

## Migration safety

`backend/Dockerfile` starts only Uvicorn; it does not migrate on startup.
Local Compose runs migrations through one dedicated service. Render Free has
no one-off job/SSH path; an owner may run an approved migration from a trusted
operator machine, after backup/restore verification. Use
expand/migrate/contract migrations and preserve compatibility with the
previous app version. Do not reverse a destructive migration as a rollback
shortcut.
