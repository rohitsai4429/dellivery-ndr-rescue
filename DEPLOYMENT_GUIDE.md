# Free competition demo deployment (prepared, not deployed)

This plan targets Vercel Hobby, one Render Free web service, and Neon Free
PostgreSQL. It creates no paid compute, Render database, private service, or
persistent disk. No deployment, database migration, or hosted URL has been
verified. `render.yaml` remains the separate Dellivery configuration.

## Limits of a $0 deployment

- **Render Free** has 512 MB RAM and 0.1 CPU, sleeps after 15 minutes without
  inbound traffic, and may take about a minute to wake. Its filesystem is
  ephemeral. The workspace includes 750 Free instance hours per month; when
  exhausted, Free web services are suspended until the next month. Render
  also documents that unusually high outbound traffic to external databases
  can suspend a Free service. With no payment method, usage over included
  bandwidth suspends services and exhausted build minutes disable new builds
  rather than add paid usage. Free compute is not suitable for an uptime
  guarantee.
- **Neon Free** includes 100 CU-hours per project/month, 1 GB database storage
  per project, 5 GB public network transfer per project/month, and up to 6
  hours of change history. Compute scales to zero after inactivity. Quota
  exhaustion can suspend compute or reject writes; Free has no uptime SLA or
  scheduled backups.
- **Vercel Hobby** is $0 with plan usage limits. Do not select paid add-ons or
  upgrade. Vercel's terms restrict Hobby to personal or non-commercial use.
  The owner must confirm this competition demo qualifies; if this is
  commercial/business use, Vercel Hobby is not an allowed target and there is
  no verified compliant $0 substitute in this task.
- Use synthetic demonstration content only. Vercel's Hobby terms allow
  submitted content to be used for AI/model training; do not put real customer
  PII or confidential operational data in this deployment.
- The backend currently sends customer verification OTP only using SMTP.
  Render Free blocks outbound SMTP on ports 25, 465, and 587. This repo has no
  implemented HTTPS email-provider client (`OTP_MAILER_URL` is currently not
  consumed). Therefore customer email OTP flows will fail closed until an
  owner supplies an approved, genuinely free HTTPS mail delivery integration.
  Do not disable auth or weaken OTP checks to work around this limitation.
- A new Neon database needs the repository migrations before the application
  can use its schema. Do not run them until the required backup/restore
  verification and owner approval are complete. Render Free has no one-off
  job or shell access; the approved migration must be run by an owner from a
  trusted operator machine against the Neon direct URL.

These are free-tier service configurations, not a promise of continuously
available production hosting. If any provider requires a payment method,
upgrade, or paid resource for this project, stop; do not accept it.
See the provider's current limits and terms: [Render Free](https://render.com/docs/free),
[Neon plans](https://neon.com/docs/introduction/plans), [Vercel Hobby](https://vercel.com/docs/plans/hobby),
and [Vercel terms](https://vercel.com/legal/terms).

## Render: one Free FastAPI service

1. In Render, choose **New → Blueprint Instance**, connect this repository and
   `main`, and set the Blueprint path to `render.competition-demo.yaml`.
   Review the plan before applying: it must show exactly one **Free** web
   service, `dellivery-ndr-rescue-competition-demo`. Do not add a Render
   Postgres database, private service, disk, worker, or paid resource.
2. The Blueprint selects Dockerfile `backend/Dockerfile`, root build context,
   Singapore region, and `/ready` health check. It embeds Mock TMS in the
   FastAPI process using ASGI transport. Synthetic-only mode prevents loading
   any excluded/private dataset. No external `TMS_MOCK_URL` or second TMS
   service is used.
3. Keep the Blueprint's exact non-secret values:

   | Render variable | Value |
   |---|---|
   | `APP_ENV` | `production` |
   | `DEBUG` | `false` |
   | `TMS_PROVIDER` | `mock` |
   | `TMS_USE_MOCK` | `true` |
   | `TMS_MOCK_IN_PROCESS` | `true` |
   | `MOCK_TMS_SYNTHETIC_ONLY` | `true` |
   | `ALLOW_PRODUCTION_MOCK_TMS` | `true` |
   | `ENABLE_DEMO_MODE` | `true` |
   | `ENABLE_EVAL_ENDPOINTS` | `false` |
   | `ENABLE_LIVE_LLM_IN_CHAT` | `false` |
   | `SESSION_COOKIE_SECURE` | `true` |
   | `SESSION_TTL_HOURS` | `12` |
   | `TMS_RATE_LIMIT` | `30` |
   | `TMS_MAX_RETRIES` | `3` |
   | `TMS_TIMEOUT_SECONDS` | `15` |
4. Configure protected variables in the Render Environment page:
   - `DATABASE_URL`: Neon Free **pooled** connection string (runtime).
   - `DATABASE_URL_UNPOOLED`: Neon Free **direct/unpooled** connection string
     (migration-only; do not run a migration yet).
   - `CORS_ORIGINS`: JSON array containing only the actual Vercel HTTPS origin,
     e.g. `["https://<verified-vercel-domain>"]` after you have copied the real
     domain from Vercel.
   - `OPERATIONS_TENANT_KEYS`: JSON mapping of the approved tenant fingerprint
     to a unique, high-entropy operations key.
   - `TENANT_FINGERPRINT_KEY`, `EVALUATION_CREDENTIAL_ENCRYPTION_KEY`,
     `DEMO_TMS_API_KEY`, and `OTP_HMAC_SECRET`: unique random secrets from the
     approved secret manager. Keep them stable for the lifetime of the data;
     do not reuse each other.
   - `SESSION_SECRET` is generated by the Blueprint. Do not replace it with a
     public/client-side value.

   Generate no secrets in Vercel and never set a secret in any `VITE_*`
   variable. No SMTP settings are supplied because Render Free blocks those
   SMTP ports. Leave live AI and Dellivery credentials unset.
5. Keep Render on the Free compute plan and do not attach a payment method for
   this deployment. If the workspace already has a payment method and billing
   cannot be disabled for overages, do not deploy; `plan: free` alone is not a
   no-charge guarantee. Monitor included hours, bandwidth, and build minutes
   in the Render dashboard; stop traffic/builds if a free quota is exhausted
   rather than upgrading.

## Neon: free PostgreSQL connection strings

1. In Neon, create a project on the **Free** plan and use its default branch,
   database, and role. Do not create additional projects/branches or enable
   any paid plan/add-on for this demo.
2. In **Connect**, select the project branch, database, and role. Copy the
   generated connection string twice:
   - Leave connection pooling enabled for `DATABASE_URL`.
   - Turn connection pooling off for `DATABASE_URL_UNPOOLED`.
3. Use the actual strings from Neon as generated. They have this general
   format (illustrative only; do not copy the placeholder values):

   ```text
   postgresql://<role>:<password>@<project>-pooler.<region>.aws.neon.tech/<database>?sslmode=require&channel_binding=require
   postgresql://<role>:<password>@<project>.<region>.aws.neon.tech/<database>?sslmode=require&channel_binding=require
   ```

   This backend converts `postgresql://` to `postgresql+asyncpg://` and
   enforces TLS for `.neon.tech` hosts. Store both actual values only in
   Render's protected variables. Never put them in Vercel or source control.
4. Keep under Neon's Free storage/compute/egress limits. Before any schema
   migration, complete and document the owner's backup/restore check and
   approval. Do not run `alembic upgrade`, `stamp`, a production query that
   changes state, or a restore as part of this preparation.

## Vercel Hobby: static frontend and same-origin proxy

1. Import the repository into a Vercel **Hobby** project. Set Root Directory
   to `frontend`. Keep the committed `frontend/vercel.json` settings:
   framework Vite, install `npm ci`, build `npm run build`, output `dist`.
   It routes API/health/readiness to the Vercel proxy function, preserving the
   browser's same-origin session cookie.
2. In Vercel **Settings → Environment Variables**, set:
   - `API_BACKEND_ORIGIN` (Production and any enabled Preview): the exact
     `https://` origin displayed by the Render demo Web Service, with no path
     or trailing slash. This is server-side; do not prefix it with `VITE_`.
   - `VITE_COMPETITION_DEMO_MODE=true` (Production and each demo Preview):
     public build-time disclosure flag. Redeploy after changing it.
3. Do not add any other secret as a `VITE_*` variable. The proxy validates that
   `API_BACKEND_ORIGIN` is a bare HTTPS origin and reports missing/invalid
   configuration or upstream failure instead of falling back to another
   host.
4. Preview deployments must use an explicitly verified backend origin and
   demo flag, or be disabled. Never copy a guessed or live Dellivery origin.

## Exact local checks and post-deployment verification

Run local checks from the repository root:

```powershell
Set-Location backend
uv sync --locked
uv run --locked ruff check app migrations ../mock_tms tests
uv run --locked pytest -q -m "not integration and not external"
uv run --locked alembic heads
Set-Location ../frontend
npm ci
npm run test
npm run test:e2e
npm run typecheck
npm run lint
npm run build
```

After an owner-approved deployment, copy the actual HTTPS origins from the
Render and Vercel dashboards; do not substitute these placeholders:

```powershell
$RenderOrigin = "https://<actual-render-service-origin>"
$VercelOrigin = "https://<actual-vercel-project-origin>"

Invoke-RestMethod "$RenderOrigin/health" | ConvertTo-Json -Depth 8
Invoke-RestMethod "$RenderOrigin/ready" | ConvertTo-Json -Depth 8
Invoke-RestMethod "$VercelOrigin/health" | ConvertTo-Json -Depth 8
Invoke-RestMethod "$VercelOrigin/ready" | ConvertTo-Json -Depth 8
curl.exe -i "$VercelOrigin/api/auth/me"
```

Confirm Render `/ready` returns `status: ready`, `database: connected`,
`tms_mode: mock`, and `tms_provider: mock`; it does not expose
`mock_tms_status`. That status is available only through the authenticated
operations system-health endpoint. `/health` and `/ready` through Vercel must
show the same backend responses. The unauthenticated `/api/auth/me` request
should return the backend's unauthenticated response, not a Vercel 404/500.
Also load the Vercel site in a browser and confirm the persistent
`DEMO MODE — SIMULATED TMS DATA` label, simulated shipment records, and
simulated/no-carrier-update language. Save HTTP status/output and dashboard
deployment commit evidence. These checks are instructions, not completed
results; no hosted origins are known or verified here.

## Live Dellivery mode is separate

`render.yaml` remains the live-provider Blueprint. It selects Dellivery with
mock mode off. Do not use it for this demo and do not let an integration error
switch to Mock TMS. Live mode still requires the TMS owner's HTTPS base URL,
credentials, schema verification, and approval.

## Database release gate and rollback

The application container never runs migrations at startup. Render Free has
no supported one-off job/SSH execution route; an owner can run the approved
migration from a trusted local operator environment only after backup/restore
verification and explicit approval. Use the Neon direct `DATABASE_URL_UNPOOLED`
only for that approved migration and verify Alembic head `d8e4f1a6b2c9`.
Until then, the empty Neon project is not ready for the app. Do not run
migrations in this task.

For application rollback, use provider rollback controls without downgrading
the database. For data recovery, restore only to a separate approved target
and perform a separately approved traffic change.
