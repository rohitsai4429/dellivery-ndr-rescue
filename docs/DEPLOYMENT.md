# Deployment status

The project is not approved or ready for production deployment. See the root
`DEPLOYMENT_GUIDE.md`, `PRODUCTION_ENV_CHECKLIST.md`, and
`RELEASE_READINESS.md` for the current audit and release gates.

The checked-in Render Blueprint is configured for a mock TMS service. Official
TMS functionality remains blocked until the provider endpoint, authentication,
request/response contract, webhook behavior, and tenant isolation are verified
against an authorized official sandbox. Do not represent mock results as
official integration results.

No hosted Render or Vercel service was created or changed by this audit. The
Vercel rewrite currently names the expected Render service hostname; verify it
against the actual service before a future approved deploy. The local
PostgreSQL instance reports migration `e1f2a3b4c5d6` at head. That says nothing
about a future hosted database until it is connected and checked independently.

## Local stack

```powershell
docker compose up --build
```

Expected local endpoints are defined by `docker-compose.yml`. Check `/health`
for process health and `/ready` for database readiness. Never run migrations
against a production database until its backup and restore plan is confirmed.
