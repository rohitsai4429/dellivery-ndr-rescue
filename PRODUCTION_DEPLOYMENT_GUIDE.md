# Production Deployment Guide (Preparation Only)

**No deployment is authorized or verified by this preparation.** Use
[DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) for exact Vercel Hobby,
Render Free, Neon Free, and Brevo Free dashboard steps and environment values.

## Release gates

- Confirm the exact approved commit and all local checks before connecting
  Git-based deployment.
- Configure Vercel Hobby with root `frontend`, install command `npm ci`,
  build command `npm run build`, and output `dist`. Set server-side
  `API_BACKEND_ORIGIN` to the verified Render HTTPS origin. Vercel rewrites
  `/api`, `/api/*`, `/health`, and `/ready` through the Edge proxy; API calls
  are same-origin.
- Configure one Render Free Web Service from `render.competition-demo.yaml`.
  Mock TMS runs in-process and uses synthetic-only records; do not create a
  private service, database, disk, or paid resource. `render.yaml` remains the
  separate live Dellivery configuration.
- Keep tenant isolation, authentication, authorization, rate limits, request
  validation, encrypted secrets, and audit/event logging enabled. The explicit
  demo banner and simulated/no-carrier-update copy must be visible.
- Use Brevo only if its Free plan enables transactional API delivery and the
  configured sender is verified. Missing/rejected Brevo configuration leaves
  OTP unavailable; it never falls back to SMTP or bypasses auth.
- Do not set secrets as `VITE_*`. `API_BACKEND_ORIGIN` is a Vercel server-side
  variable. Use the actual Vercel origin in Render `CORS_ORIGINS`; do not
  invent URLs.
- Use Neon pooled `DATABASE_URL` for runtime and direct
  `DATABASE_URL_UNPOOLED` for an explicitly approved migration only.
- Do not execute a production migration until the owner has verified a
  backup/restore to an isolated target and given explicit approval. The
  expected Alembic head is `d8e4f1a6b2c9`.
- Do not enable live AI or Dellivery in the competition demo.

## Post-approval verification

Follow the exact local test commands and hosted `/health`, `/ready`, and
same-origin API checks in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md). Verify
the connected database, mock provider, demo disclosure, synthetic records,
and OTP delivery only after provider setup. Record actual deployment URLs and
provider build/deployment status; do not report completion based on a
configuration file or local test.

`backend/Dockerfile` starts Uvicorn without applying migrations. Render Free
has no supported one-off job/SSH route; if the backup/restore and approval
gates are met, run a migration from an owner-controlled operator environment
and verify the expected head. Application rollback must not downgrade or
overwrite the database.
