# Release Execution Report

**Status: local preparation validated; not deployed.** This report began as a
record of the prior Cloudflare-focused checkpoint. The selected frontend host
has since been corrected to Vercel Hobby; see
[DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md). The historical test and CI results
below apply to their named earlier commits, not the Vercel correction checks
recorded here. No Render, Vercel, Cloudflare, Neon, or Brevo resource was
created or changed. No production migration or provider API call was made.

## Historical Cloudflare checkpoint architecture and security

- Frontend target is Cloudflare Pages Free, built from `frontend` with
  `npm ci && npm run build` and `dist`. Pages Functions route only `/api`,
  `/api/*`, `/health`, and `/ready`; static assets are excluded from Functions
  invocation. The proxy uses the runtime `API_BACKEND_ORIGIN`, validates a
  bare HTTPS origin, preserves method/body/query/cookies/headers/status/CORS,
  and surfaces upstream errors without host fallback.
- Backend target remains exactly one Render Free web service. The competition
  Blueprint keeps synthetic Mock TMS in-process; no Render database, private
  service, disk, or paid plan is added. Dellivery live mode remains separate
  and cannot silently fall back to Mock TMS.
- Optional Brevo OTP delivery uses the fixed HTTPS transactional-email API.
  Selection is explicit; missing configuration and provider failures fail
  closed, with no SMTP fallback or authentication bypass. OTP/API secrets are
  not logged. Brevo account access, verified sender, and actual delivery are
  not configured or verified.
- Existing authentication, tenant isolation, authorization, input validation,
  rate limits, encryption, audit/event logging, and visible demo disclosures
  remain enabled. No secret is introduced as a `VITE_*` value.
- Neon runtime/migration variables remain `DATABASE_URL` (pooled) and
  `DATABASE_URL_UNPOOLED` (direct). The official live Dellivery Blueprint is
  unchanged.

## Historical checkpoint local verification

- Backend Ruff: **passed** (`uv run --locked ruff check app ../mock_tms tests`).
- Backend deterministic suite: **154 passed, 7 deselected** using
  `pytest -q -m "not integration and not external"`. The 7 database/TMS
  integration and external AI tests were not run: an ignored root `.env`
  exists and its database target was not inspected or used; external tests may
  contact providers or incur costs. Deterministic tests used a local dummy
  database URL and did not connect to it.
- Alembic metadata: **one head, `d8e4f1a6b2c9`**. This read-only command did
  not run a migration.
- Frontend Vitest: **18 passed**. Playwright E2E: **3 passed**; its Vite
  console showed expected connection-refused logs for unmocked local API
  routes because no backend was running. Typecheck and lint passed.
- Frontend production build passed. It emitted two existing Zod/Rollup
  annotation warnings; output includes `dist/_routes.json`.
- Backend production Docker image build passed. Render YAML and Cloudflare
  route JSON assertions passed: exactly one Render Free web service and only
  the four intended Pages Functions paths.
- No live TMS/AI/Brevo request, hosted probe, database mutation, or production
  migration was made.

## Historical checkpoint commit and remote CI

- Implementation commit: `6484c30b1078af9c0098e0993c6015f79851592b`
  (`Add Cloudflare Pages proxy and Brevo OTP provider`), pushed to `main`.
- GitHub Actions CI run [#10](https://github.com/rohitsai4429/dellivery-ndr-rescue/actions/runs/51976374923)
  completed **success** for that exact commit SHA.
- This report update records the verified run; it does not change application
  code. Documentation-only follow-up commit
  `b873c36f0de0681d348547e140abaa9eea10e21a` also passed GitHub Actions CI
  run [#11](https://github.com/rohitsai4429/dellivery-ndr-rescue/actions/runs/51976541095).

## Vercel correction local verification

- Restored Vercel Hobby as the selected Vite frontend host and added a
  same-origin Edge proxy that uses the shared HTTPS-validated backend proxy.
  Cloudflare Pages remains a separate alternative.
- Frontend Vitest: **24 passed**. Playwright E2E: **3 passed**. Typecheck,
  lint, and production build passed; build emitted two existing Zod/Rollup
  annotation warnings.
- Backend Ruff passed; deterministic backend tests: **154 passed, 7
  deselected**. Alembic reports the unchanged head `d8e4f1a6b2c9`.
- Vercel JSON/build/routes and the competition Render Blueprint were
  validated: one Render Free web service, in-process synthetic Mock TMS, no
  sidecar or paid resource. No production migration, provider request,
  deployment, or hosted URL check was performed.

## Deployment blockers and remaining verification

- Brevo Free transactional access, sender verification, protected API key, and
  actual OTP delivery must be configured by the account owner. Until then,
  customer OTP remains unavailable; do not weaken authentication.
- Actual Vercel and Render origins are unknown. Configure Vercel
  `API_BACKEND_ORIGIN` from the real Render dashboard URL and set Render
  `CORS_ORIGINS` to the actual Vercel origin. No URL is fabricated here.
- Neon Free project/connection values, account quotas, and an isolated
  backup/restore procedure must be confirmed. Production migration remains
  blocked on verified backup/restore and owner approval.
- Hosted health/readiness, frontend-to-backend cookies/CORS, demo disclosure,
  and tenant-isolation checks remain unverified. Deployment is not complete.

See [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) for dashboard steps and exact
environment-variable names. That guide uses placeholders only where the
provider-generated URL or owner secret is required.
