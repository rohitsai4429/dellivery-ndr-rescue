# Deployment guide (prepared, not executed)

This guide prepares Render (FastAPI + mock TMS) and Vercel (Vite frontend).
The project is currently **NOT READY** for production. Official TMS is
**BLOCKED pending verification**. No command below was run against hosted
infrastructure.

## Configuration

1. Provision a managed PostgreSQL database with backups and a documented
   restore procedure. Set `DATABASE_URL`; set `DATABASE_URL_UNPOOLED` if the
   provider gives a separate direct migration URL.
2. Review `render.yaml` before using it. It defines a free-tier mock service
   and a backend; the free tier is not an availability commitment.
3. Create a Vercel project with root directory `frontend`. The checked-in
   `frontend/vercel.json` builds the SPA and rewrites API and health requests
   to the expected Render hostname. Confirm that hostname before using it.
4. Set production environment values using `PRODUCTION_ENV_CHECKLIST.md`.
   Use exact frontend origins for CORS, strong stable signing/encryption keys,
   and `SESSION_COOKIE_SECURE=true`.
5. Keep `TMS_USE_MOCK=true` while only the mock service is verified. Do not
   enter official credentials until the official integration has passed its
   verification gate.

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
