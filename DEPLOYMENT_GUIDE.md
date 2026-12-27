# Free competition demo deployment (prepared, not deployed)

Target: Vercel Hobby, one Render Free FastAPI service, Neon Free PostgreSQL,
and Brevo Free transactional email. Mock TMS runs in-process in FastAPI and
uses synthetic-only records. No service has been provisioned or deployed by
this change; no production database migration was run.

Vercel serves the Vite SPA from `frontend/dist`. The root-level `vercel.json`
rewrites `/api`, `/api/*`, `/health`, and `/ready` through the root
`api/proxy/[...path].ts` Edge Function. The function reads
`API_BACKEND_ORIGIN` server-side, requires a bare HTTPS origin, preserves
request methods, bodies, query strings, cookies, headers, response
status/headers, and surfaces upstream errors without falling back to another
backend.

## Free-plan boundaries

- **Vercel Hobby:** free with monthly usage limits, including up to 1,000,000
  Function invocations and 4 CPU-hours under the current plan. Hobby usage is
  subject to limits; do not upgrade, add paid resources, or attach billing.
  Vercel's current terms limit Hobby use to personal or non-commercial use and
  allow submitted content to be used for AI/model training. Confirm that the
  competition demo qualifies before deployment; if it does not, Vercel Hobby
  is not an eligible host under the ₹0 constraint. Use synthetic demo data
  only. See
  [Hobby plan limits](https://vercel.com/docs/plans/hobby) and
  [Vercel terms](https://vercel.com/legal/terms).
- **Render Free:** the Blueprint defines only one Free Web Service. Free
  instances sleep when idle, have limited CPU/RAM and included monthly hours,
  and use an ephemeral filesystem. Do not add a database, private service,
  disk, worker, or paid resource. A free instance is not an uptime guarantee.
  See [Render Free](https://render.com/docs/free).
- **Neon Free:** compute, storage, egress, and history are limited; there is no
  production recovery guarantee. Do not exceed the Free allowances or upgrade.
  See [Neon plans](https://neon.com/docs/introduction/plans).
- **Brevo Free:** current pricing advertises Free forever, no credit card, and
  300 email sends per day. The account must have transactional email enabled
  and an authorized sender. Confirm the account's live quota/eligibility in
  Brevo before relying on OTP delivery. Do not upgrade or attach a payment
  method. If Brevo will not enable the API and verified sender on Free, leave
  OTP blocked; do not bypass authentication.
- No paid LLM calls are needed for the demo: `ENABLE_LIVE_LLM_IN_CHAT=false`.
  Use synthetic records only. Do not enter real customer or confidential
  shipment data.

If any provider requires a paid plan, billing upgrade, or payment method, stop.
Free service settings are not a promise of availability or included quota.

## 1. Brevo Free: optional HTTPS OTP delivery

1. Create/use a Brevo Free account without adding a payment method. In Brevo,
   enable transactional email only if the Free account makes it available.
   Verify the sender address/domain using Brevo's
   [sender setup instructions](https://help.brevo.com/hc/en-us/articles/208836149-Create-a-new-sender-From-name-and-From-email).
2. Open **SMTP & API → API keys** (or the official
   [API keys page](https://app.brevo.com/settings/keys/api)), select **Generate
   a new API key**, and copy it once. Brevo's API sends email using
   `POST https://api.brevo.com/v3/smtp/email` and the `api-key` header; the
   backend uses this fixed HTTPS endpoint and never logs the key or OTP.
   See [Brevo API key authentication](https://developers.brevo.com/docs/api-key-authentication)
   and [transactional email](https://developers.brevo.com/docs/send-a-transactional-email).
3. If the account does not show transactional email/API sending on its Free
   plan, or requires payment details/upgrade, stop and report customer email
   OTP as blocked. No SMTP-to-API or API-to-SMTP fallback occurs.

Configure these values later in the Render Free service's protected
**Environment** settings:

| Variable | Value |
|---|---|
| `OTP_EMAIL_PROVIDER` | `brevo` (set by the demo Blueprint) |
| `BREVO_API_KEY` | API key copied from Brevo; secret |
| `BREVO_SENDER_EMAIL` | Exact verified sender email; protected environment value |
| `BREVO_SENDER_NAME` | `Dellivery NDR Rescue AI` (Blueprint default) |
| `OTP_HMAC_SECRET` | Unique random secret, at least 32 characters |

If `BREVO_API_KEY` or `BREVO_SENDER_EMAIL` is missing, OTP issuance returns the
existing unavailable response (503) and does not attempt SMTP. A Brevo
rejection/network error also fails closed with the existing generic delivery
failure behavior.

## 2. Neon Free: PostgreSQL URLs

1. In Neon, create/use a project on the **Free** plan, with its default branch,
   database, and role. Do not create additional resources or upgrade.
2. In **Connect**, copy the generated connection URL twice:
   - Pooling enabled → Render `DATABASE_URL` (application runtime).
   - Pooling disabled/direct → Render `DATABASE_URL_UNPOOLED` (migration-only).
3. Use the actual URLs copied from Neon; do not construct or guess a host.
   They typically start with `postgresql://`. The application converts this
   scheme to `postgresql+asyncpg://` and enforces TLS for Neon hosts. Store
   both values only in Render's protected environment, never in Cloudflare or
   a `VITE_*` variable.
4. Do not run `alembic upgrade`, `stamp`, or any production migration until
   the owner verifies backup/restore to an isolated target and explicitly
   approves the migration. Keep the expected Alembic head at
   `d8e4f1a6b2c9`.

## 3. Render Free: one FastAPI service

1. In Render, choose **New → Blueprint Instance**, connect this repository and
   branch `main`, and select `render.competition-demo.yaml`. Before applying,
   confirm the plan preview contains exactly one **Free Web Service** named
   `dellivery-ndr-rescue-competition-demo`.
2. Confirm the Blueprint is using `backend/Dockerfile`, root build context,
   Singapore region, and `/ready` health check. Do not add Render PostgreSQL,
   a private service, disk, worker, or any paid resource.
3. Let the Blueprint set the demo values below. The application-specific mock
   gate requires all of them; Dellivery remains a separate adapter and errors
   do not switch to Mock TMS.

   | Render variable | Demo value |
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
   | `DEMO_ADMIN_KEY` | unique high-entropy secret, at least 32 ASCII characters |
   | `OTP_EMAIL_PROVIDER` | `brevo` |
   | `BREVO_SENDER_NAME` | `Dellivery NDR Rescue AI` |
   | `SESSION_COOKIE_SECURE` | `true` |
   | `SESSION_TTL_HOURS` | `12` |
   | `TMS_RATE_LIMIT` | `30` |
   | `TMS_MAX_RETRIES` | `3` |
   | `TMS_TIMEOUT_SECONDS` | `15` |

4. Set the following values in the Render Environment page using protected
   fields. Do not paste credentials into source control, build arguments,
   logs, or Vercel:
   - `DATABASE_URL`, `DATABASE_URL_UNPOOLED` — the pooled/direct Neon URLs
     described above.
   - `CORS_ORIGINS` — JSON array with only the exact Vercel production origin
     copied from its dashboard, for example
     `["https://<actual-project>.vercel.app"]`. No wildcard.
   - `OPERATIONS_TENANT_KEYS` — set to `{}` when the demo admin is the only
     administrator. If ordinary tenant operators are also needed, use a JSON
     object mapping only their non-demo fingerprints to unique high-entropy
     operations keys; never include the seeded demo fingerprint.
   - `DEMO_ADMIN_KEY` — a separate high-entropy secret of at least 32 ASCII
     characters for the seeded demo tenant's admin login. Keep it in Render
     only; do not add it to `OPERATIONS_TENANT_KEYS`, any `VITE_*` variable,
     source control, logs, or API responses. The public demo tenant remains
     isolated from ordinary operations-key tenants.
   - `TENANT_FINGERPRINT_KEY`, `EVALUATION_CREDENTIAL_ENCRYPTION_KEY`,
     `DEMO_TMS_API_KEY`, `OTP_HMAC_SECRET` — unique random keys from the
     approved secret manager; do not reuse any key.
   - `GOOGLE_CLIENT_ID` — the OAuth client ID for this app.
   - `BREVO_API_KEY`, `BREVO_SENDER_EMAIL` — only after verifying Brevo Free
     transactional access and the exact sender.
   - `SESSION_SECRET` is generated by the Blueprint; keep it private.
5. Do not configure Dellivery credentials/base URL, SMTP settings, live LLM
   secrets, `TMS_MOCK_URL`, or any `VITE_*` value in Render. The demo only
   uses in-process synthetic Mock TMS.
   `DEMO_ADMIN_KEY` is accepted only while `ENABLE_DEMO_MODE=true`,
   `TMS_USE_MOCK=true`, `TMS_PROVIDER=mock`, `TMS_MOCK_IN_PROCESS=true`, and
   `MOCK_TMS_SYNTHETIC_ONLY=true` are all active. Keep those Blueprint values
   unchanged to prevent the demo admin session from operating against a live
   TMS provider.

## 4. Vercel Hobby: Vite frontend and same-origin API proxy

1. Import the repository into Vercel and create a Hobby project. The
   repository supports either Root Directory: `frontend` uses
   `frontend/vercel.json` and `frontend/api/proxy/[...path].ts`; repository
   root (`.`) uses root `vercel.json` and `api/proxy/[...path].ts`. Both
   configurations build the same frontend and have identical API rewrites.
   Keep the existing Root Directory if it is `frontend`; do not use a custom
   Build Command or Output Directory that conflicts with the selected config.
2. In **Settings → Environment Variables**, set the following for Production:
   - `API_BACKEND_ORIGIN` — `https://dellivery-ndr-rescue-ml28.onrender.com`
     for the current Render service. This is a server-side Edge Function
     variable; never prefix it with `VITE_` or add a path/trailing slash.
   - `VITE_COMPETITION_DEMO_MODE=true` — public build-time demo disclosure.
   - `VITE_GOOGLE_CLIENT_ID` — the public Google OAuth client ID, if Google
     sign-in is enabled. Never put an OAuth client secret, API key, or other
     secret in a `VITE_*` variable.
3. Use Vercel Git integration with `main` as the Production Branch. Disable
   Preview deployments for this demo, or separately configure the preview's
   `API_BACKEND_ORIGIN`, build variables, exact `CORS_ORIGINS`, and OAuth
   origins. Do not point previews at live Dellivery.
4. In either Root Directory configuration, `/api` and `/api/*` rewrites are
   ordered before the SPA fallback and reach the corresponding Edge Function;
   `/health` and `/ready` map to the matching FastAPI paths. Both entrypoints
   call one shared proxy implementation, which preserves methods, bodies,
   query strings, session cookies, and upstream response headers while
   validating the configured HTTPS origin. After pushing a change to `main`,
   confirm Vercel created and promoted a new Production deployment from that
   commit before checking the live API routes.
5. Keep Vercel on Hobby and do not add paid features. If the account requires
   an upgrade or paid resource, stop. Check usage limits in the Vercel
   dashboard; do not treat included quotas as an uptime guarantee.

The Cloudflare Pages implementation under `frontend/functions/` and
`frontend/public/_routes.json` is retained as a separate alternative only.
It is not the selected or primary deployment path for this release.

## Synthetic demo data initialization

The demo seeder creates 2,000 synthetic shipments and 400 synthetic customers
for the configured demo tenant, along with brands, conversations, messages,
simulated rescue actions/voice calls, and timeline events. Delivery-agent
assignments are stored as synthetic timeline metadata; the application does
not currently have separate delivery-agent, NDR-case, or rescue-event tables.
It does not create reminders or contact an external provider. Existing rows
are not updated or deleted, and the script is safe to rerun.

The script defaults to a dry run. Remote writes require the direct Neon URL,
`--apply`, and exact host, database, and tenant-prefix checks. The current
competition-demo profile enables this guarded seed at container startup only
for the isolated `recovery-test-20261227` endpoint. The regular `render.yaml`
service explicitly keeps startup seeding disabled; do not point the demo
profile at Neon `main`.

The relevant endpoint and tenant prefix are public identifiers, not
credentials. The database password previously appeared in conversation and
an IDE selection; rotate the Neon role password and update the local root
`.env` and Render database variables before running the remote seed. Do not
paste or print either connection URL.

From the repository root, first review the no-write plan:

```powershell
Set-Location backend
uv run --locked python -m scripts.seed_demo `
  --use-unpooled `
  --expected-host ep-fragrant-lake-biowniys.c-5.ap-southeast-1.aws.neon.tech `
  --expected-database dellivery `
  --expected-tenant-prefix 5d7301f8cdb1
```

Only after the displayed target and tenant prefix match the isolated demo
branch and the authenticated admin scope, apply the seed:

```powershell
uv run --locked python -m scripts.seed_demo `
  --use-unpooled `
  --expected-host ep-fragrant-lake-biowniys.c-5.ap-southeast-1.aws.neon.tech `
  --expected-database dellivery `
  --expected-tenant-prefix 5d7301f8cdb1 `
  --apply
```

The apply command verifies that all 2,000 deterministic demo shipment keys
exist afterward and prints tenant-scoped counts without printing credentials.
The Docker image includes the same script for owner-controlled execution.
Startup seeding is isolated to `render.competition-demo.yaml`; no migration or
production-main write is part of this flow.

## Exact validation commands

Local checks from the repository root (the external AI calls are excluded to
avoid third-party usage; production migrations are not run):

```powershell
Set-Location backend
uv sync --locked
uv run --locked ruff check app migrations ../mock_tms tests
uv run --locked pytest -q -m "not external"
uv run --locked alembic heads
Set-Location ../frontend
npm ci
npm run test
npm run typecheck
npm run lint
npm run build
```

After an owner-approved deployment, copy the actual hostnames from the
Vercel and Render dashboards (do not use placeholders):

```powershell
$VercelOrigin = "https://<actual-project>.vercel.app"
$RenderOrigin = "https://<actual-render-service>.onrender.com"

Invoke-RestMethod "$RenderOrigin/health" | ConvertTo-Json -Depth 8
Invoke-RestMethod "$RenderOrigin/ready" | ConvertTo-Json -Depth 8
Invoke-RestMethod "$VercelOrigin/health" | ConvertTo-Json -Depth 8
Invoke-RestMethod "$VercelOrigin/ready" | ConvertTo-Json -Depth 8
curl.exe -i "$VercelOrigin/api/customer/auth/me"
```

Verify direct and proxied readiness report the same backend status, connected
database, `tms_mode: mock`, and `tms_provider: mock`. The unauthenticated
customer-auth request should have the same auth-required status through Vercel
as it does against the backend, not a Vercel 404/500. Register/login with a
synthetic account only after Brevo sender/API setup; confirm OTP delivery and
verify that failures remain fail-closed. In the browser, confirm the persistent
`DEMO MODE — SIMULATED TMS DATA` label, simulated shipment records, and explicit
simulated/no-carrier-update action copy. These are instructions only: no hosted
URLs or deployment results have been verified.

## Live Dellivery mode and database safety

`render.yaml` remains the separate live Dellivery Blueprint and keeps mock
mode off. Do not use it for the competition demo, and do not let an integration
failure switch to mock mode. Live mode still requires the TMS owner's HTTPS
base URL, authorized credentials, schema verification, and approval.

The application container never runs migrations at startup. Render Free has
no supported one-off job/SSH route; an owner may run an approved migration
from a trusted operator environment only after backup/restore verification
and explicit approval. Use the Neon direct URL only for that separately
approved migration and verify `d8e4f1a6b2c9`. No production migration is part
of this preparation. Application rollback uses provider controls and does not
downgrade or overwrite the database.
