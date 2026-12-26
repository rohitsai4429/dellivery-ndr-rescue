# Deployment guide (prepared, not executed)

This guide prepares Render (FastAPI + explicitly selected TMS provider) and
Vercel (Vite frontend). No command below was run against hosted infrastructure.
The competition demo uses simulated TMS data and must not be presented as a
live carrier integration. `render.yaml` remains the Dellivery live-provider
configuration; `render.competition-demo.yaml` is the separate, explicitly
labelled mock-demo configuration.

## Competition demo configuration

1. Select `render.competition-demo.yaml` as the Render Blueprint file. It
   creates a separately named backend and a private Mock TMS service, so it
   does not modify the existing live Dellivery service in `render.yaml`.
   The private Mock TMS service uses a paid `0.5c-512mb` plan; verify the
   associated cost in Render before creating it.
2. Keep the Render service's runtime `APP_ENV=production` and set exactly:

   | Render variable | Demo value |
   |---|---|
   | `DEBUG` | `false` |
   | `TMS_PROVIDER` | `mock` |
   | `TMS_USE_MOCK` | `true` |
   | `ALLOW_PRODUCTION_MOCK_TMS` | `true` |
   | `ENABLE_DEMO_MODE` | `true` |
   | `ENABLE_EVAL_ENDPOINTS` | `false` |
   | `ENABLE_LIVE_LLM_IN_CHAT` | `false` |
   | `SESSION_COOKIE_SECURE` | `true` |
   | `SESSION_TTL_HOURS` | `12` |
   | `TMS_RATE_LIMIT` | `30` |
   | `TMS_MAX_RETRIES` | `3` |
   | `TMS_TIMEOUT_SECONDS` | `15` |
   | `TMS_MOCK_URL` | Render Blueprint reference to the private Mock TMS `hostport` |
   | `SMTP_USE_TLS` | `true` |

   The Blueprint preconfigures these non-secret values. It marks
   `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `EVALUATION_CREDENTIAL_ENCRYPTION_KEY`,
   `TENANT_FINGERPRINT_KEY`, `OPERATIONS_TENANT_KEYS`, `DEMO_TMS_API_KEY`,
   `OTP_HMAC_SECRET`, `CORS_ORIGINS`, `SMTP_HOST`, `SMTP_PORT`,
   `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL` for secure
   configuration. The Blueprint references the private Mock TMS service's
   `hostport` for `TMS_MOCK_URL`; both services are in the same region and the
   private service prevents public access to Mock TMS. Render generates
   `SESSION_SECRET`. Set keys only in
   Render's protected environment settings; do not put real values in YAML.
   `CORS_ORIGINS` must be a JSON array containing only the verified Vercel
   origin, for example `["https://<verified-vercel-domain>"]`. Configure
   tenant keys and demo credentials as separate, strong, unique secrets.
3. Keep the production security settings intact. Do not disable auth, tenant
   checks, authorization, input validation, rate limits, secure cookies, or
   existing action/timeline audit events to make the demo easier to access.
   The demo endpoints remain isolated behind the existing demo feature gate.
4. The frontend demo notice is a public build-time setting. In the Vercel
   project's Production environment set `VITE_COMPETITION_DEMO_MODE=true`.
   Never put backend secrets in a `VITE_` variable.
5. In Vercel set the project root to `frontend`, framework to Vite, install
   command to `npm ci`, build command to `npm run build`, and output directory
   to `dist`. In the Production environment set `API_BACKEND_ORIGIN` to the
   exact HTTPS origin shown for the competition-demo Render backend (origin
   only, no path or trailing slash), and set
   `VITE_COMPETITION_DEMO_MODE=true` in every environment using Mock TMS. For
   Preview deployments, configure `API_BACKEND_ORIGIN` to that preview's
   actual backend origin and set the demo flag accordingly, or disable
   previews; the config intentionally has no guessed fallback. Set
   `VITE_GOOGLE_CLIENT_ID` only if Google login is explicitly configured. The
   `frontend/vercel.json` routes API and health requests through the Vercel
   proxy function at `frontend/api/proxy/[...path].ts`. The function reads and
   validates `API_BACKEND_ORIGIN` at runtime, forwards session cookies, and
   returns an explicit error if the origin is missing/invalid or the backend
   cannot be reached. Never guess or substitute the live Dellivery service
   URL.
6. Verify Render `/health` and `/ready`, then verify Vercel's `/health`,
   `/ready`, login cookie flow, and a frontend API call through the rewrite.
   No deployed service or URL is claimed as verified by this preparation.

The explicit override `ALLOW_PRODUCTION_MOCK_TMS=true` is accepted only when
`APP_ENV=production`, `TMS_PROVIDER=mock`, `TMS_USE_MOCK=true`, and
`ENABLE_DEMO_MODE=true` all agree. It is rejected with Dellivery or any
conflicting configuration. Dellivery remains supported and the live adapter
is unchanged; never use mock mode as a fallback for provider failure.

## Live Dellivery configuration

Use `render.yaml` for the separate live Dellivery service only after the TMS
owner provides and approves the official integration values. It selects
`TMS_PROVIDER=dellivery` and `TMS_USE_MOCK=false`. Configure
`DELLIVERY_TMS_BASE_URL` with the owner-confirmed HTTPS base URL and
`DELLIVERY_TMS_PROVISIONING_API_KEY` in Render's protected environment.
Tenant-specific authorized TMS keys remain separate from this provisioning
key. Production startup fails closed if the provider or base URL is missing
or invalid; it never falls back to mock.

## Migration and recovery gate

The deployment task does not run migrations. Before either deployment, the
owner must approve and complete the documented backup/restore verification
and one serialized Alembic migration against the approved database. Use the
procedure in `RELEASE_EXECUTION_REPORT.md`; stop if the current database
revision is not the expected parent or the restore is not verified.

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

Only after the owner has confirmed the chosen demo/live mode, verified the
database backup/restore and migration, checked actual Render/Vercel project
ownership and URLs, and explicitly approved deployment:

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
