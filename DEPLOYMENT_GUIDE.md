# Deployment guide (prepared, not executed)

This guide prepares Render (FastAPI + explicitly selected TMS provider) and
Vercel (Vite frontend). The project is **NOT READY** for production. The
official adapter is implemented and covered by mocked tests, but live
compatibility is **BLOCKED** pending the TMS owner's hostname, credentials,
and confirmation of response/webhook schemas. No command below was run
against hosted infrastructure.

## Configuration

1. Provision a managed PostgreSQL database with backups and a documented
   restore procedure. Set `DATABASE_URL`; set `DATABASE_URL_UNPOOLED` if the
   provider gives a separate direct migration URL.
2. Review `render.yaml` before using it. It defines a free-tier mock service
   and a backend configured for official Dellivery TMS with mock mode off.
   Supply the confirmed `DELLIVERY_TMS_BASE_URL` and protected
   `DELLIVERY_TMS_PROVISIONING_API_KEY`; the backend refuses production mock
   mode and refuses an invalid/missing Dellivery host.
3. Create a Vercel project with root directory `frontend`. The checked-in
   `frontend/vercel.json` builds the SPA and rewrites API and health requests
   to the expected Render hostname. Confirm that hostname before using it.
4. Set production environment values using `PRODUCTION_ENV_CHECKLIST.md`.
   Use exact frontend origins for CORS, strong stable signing/encryption keys,
   and `SESSION_COOKIE_SECURE=true`.
5. Use `TMS_PROVIDER=mock` and `TMS_USE_MOCK=true` only in local development.
   Keep production credentials out of Git and frontend configuration.

## Build and local validation commands

From the repository root:

```powershell
docker build -f backend/Dockerfile -t dellivery-backend:release .
docker build -f mock_tms/Dockerfile -t dellivery-mock-tms:release .
docker build -f frontend/Dockerfile -t dellivery-frontend:release .
docker compose up --build
```

Before any future release, run the checks in `FINAL_SMOKE_TEST.md` and verify
`GET /health`, `GET /ready`, and the actual API origin/rewrite.

The Docker image does not run Alembic during application startup. Local
Compose uses a separate one-shot `migrate` service before starting the backend.
The current Render service remains on Free, which does not provide the paid
service pre-deploy command. Before deploying, the owner must arrange one
serialized migration run against `DATABASE_URL_UNPOOLED` and verify the
revision before releasing backend replicas. If no approved one-off migration
runner is available, deployment is blocked; do not restore migration-on-startup.

## Future deployment commands

Only after the user explicitly approves deployment and the blockers in
`RELEASE_READINESS.md` are closed:

```powershell
# Render: existing backend service only. Store these as protected environment
# variables first; this POST starts a deployment and must not be run early.
$headers = @{ Authorization = "Bearer $env:RENDER_API_KEY"; Accept = "application/json" }
Invoke-RestMethod -Method Post `
  -Uri "https://api.render.com/v1/services/$env:RENDER_SERVICE_ID/deploys" `
  -Headers $headers -ContentType "application/json" -Body "{}"

# Vercel, from the frontend directory, after confirming the Render URL:
Set-Location frontend
npx vercel deploy --prod
```

The [Render deploy API](https://api-docs.render.com/reference/create-deploy)
command above triggers an existing service deployment; it does not create or
configure a Blueprint. Vercel's documented production command is
[`vercel deploy --prod`](https://vercel.com/docs/cli/deploy). Do not push a
branch if repository auto-deploy is enabled: a push can deploy immediately.
Use the dashboard's manual deploy action only after confirming the intended
commit and environment.

## Rollback

Use the hosting provider to roll back the application image/commit. Do not
downgrade database migrations as an application rollback step. First restore a
verified database backup to a separate target, validate it, and use the
provider's documented recovery process. Keep tenant fingerprint keys stable
and preserve all prior decryption keys during encryption key rotation.
