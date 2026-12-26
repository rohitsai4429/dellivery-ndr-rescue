# Deployment status

The project is not approved or ready for production deployment. See the root
`DEPLOYMENT_GUIDE.md`, `PRODUCTION_ENV_CHECKLIST.md`, and
`RELEASE_READINESS.md` for the current audit and release gates.

The Render Blueprint selects the Dellivery provider with mock mode disabled.
Live TMS use remains blocked until the owner supplies the confirmed
`DELLIVERY_TMS_BASE_URL` and authorized credentials, and response/webhook
assumptions are verified against an approved sandbox. Do not represent mock
results as official integration results.

No hosted Vercel, Cloudflare Pages, or Render service was created or changed
by this audit. Vercel Hobby is the selected frontend target; its Edge proxy
reads `API_BACKEND_ORIGIN` as a server-side environment variable. The retained
Cloudflare Pages Functions are a separate alternative. Verify the configured
origin against the actual Render service before an approved deploy. The
current source migration head is `d8e4f1a6b2c9`; this task did not apply it to
any database.
Historical local database checks say nothing about a future hosted database
until it is connected and checked independently.

## Local stack

```powershell
docker compose up --build
```

Expected local endpoints are defined by `docker-compose.yml`. Check `/health`
for process health and `/ready` for database readiness. Never run migrations
against a production database until its backup and restore plan is confirmed.
