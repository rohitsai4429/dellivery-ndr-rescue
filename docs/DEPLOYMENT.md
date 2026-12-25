# Deployment Guide

## 1. Architecture
A low-cost architecture prepared for deployment, without relying on a laptop:
- **Frontend:** Static Vite build (`frontend/dist`) hosted on Vercel / Netlify / Cloudflare Pages / Nginx container.
- **Backend:** FastAPI container (`backend/Dockerfile`) on Render; the checked-in `render.yaml` also defines a separate mock service.
- **Database:** Neon PostgreSQL 16, provisioned in Singapore on the Free plan.
- **TMS:** Official sandbox once accessible (`TMS_USE_MOCK=false`), or isolated demo mock service (`mock_tms`) with synthetic seed data for public preview.

## 2. Local Docker Compose Startup
```powershell
docker compose up --build
```
Services:
- PostgreSQL 16: `127.0.0.1:5433`
- Mock TMS: `http://127.0.0.1:8001`
- FastAPI Backend: `http://127.0.0.1:8000`
- React Frontend: `http://127.0.0.1:5173`
- Nginx proxies `/api/` to the backend and disables access logs for the
  capability-token webhook route.

## 3. Required Production Environment Variables
| Variable | Purpose |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://...` managed Postgres URL |
| `DATABASE_URL_UNPOOLED` | Optional direct connection URL for Alembic migrations; runtime continues to use `DATABASE_URL` |
| `TMS_BASE_URL` | Official TMS URL (`https://d1koyi9gmfyw6w.cloudfront.net`) |
| `TMS_USE_MOCK` | `false` for official eval once unblocked; `true` for isolated demo |
| `TMS_MOCK_URL` | URL of mock TMS if `TMS_USE_MOCK=true` |
| `TMS_WEBHOOK_PUBLIC_BASE_URL` | Public HTTPS origin for inbound TMS webhook registration; leave blank until deployed |
| `GOOGLE_API_KEY` | Gemini API key (keep secret) |
| `LLM_MODEL` | `gemini-3.5-flash-lite` |
| `EVALUATION_CREDENTIAL_ENCRYPTION_KEY` | Generate with `Fernet.generate_key()` |
| `TENANT_FINGERPRINT_KEY` | Stable >=32 char ASCII secret |
| `OPERATIONS_TENANT_KEYS` | JSON map `{"<64-hex-fingerprint>": "<32+-ascii-key>"}` |
| `SESSION_SECRET` | Stable >=32 char secret for HttpOnly session cookies |
| `SESSION_COOKIE_SECURE` | `true` in HTTPS production |
| `CORS_ORIGINS` | JSON array of exact frontend HTTPS origin(s) |
| `ENABLE_EVAL_ENDPOINTS` | `true` ONLY in authorized competition evaluation deployment |
| `ENABLE_DEMO_MODE` | `true` if exposing isolated `/chat` demo |
| `DEMO_TMS_API_KEY` | Dedicated non-production key for mock demo mode |

## 4. Migration & Startup Procedure
`backend/Dockerfile` automatically runs the Alembic upgrade to head (currently
`4d7e9a1c6b30`) and then:
```sh
uv run uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log
```
Verify readiness after deploy:
- `GET /health` → `{"status": "healthy"}`
- `GET /ready` → `{"status": "ready", "database": "connected"}`

## 5. Rollback & Recovery
1. Before rolling back schema migrations, restore an appropriate database snapshot. The current Neon snapshot is `initial-post-migration-synthetic-demo` (`snap-spring-sun-bigcxr16`) on branch `br-round-queen-bio32x2k`; verify its contents and target branch before restoring.
2. Do **not** downgrade encryption migration `3ab72ed0c614` in production without an approved plaintext data-handling plan.
3. For backend container rollback, redeploy the previous container tag; stale `executing` actions are automatically moved to `uncertain` by `recover_stale_work()` on startup for safe operator reconciliation.
4. Keep `TENANT_FINGERPRINT_KEY` unchanged during encryption key rotations.

## 6. Deployment Status
- Production Dockerfiles (`backend/Dockerfile`, `frontend/Dockerfile`), `frontend/nginx.conf`, and `docker-compose.yml` are ready.
- **Target:** Render Free for the backend and isolated mock service, Neon Free for PostgreSQL, and Vercel Hobby for the frontend. The prepared backend URL is `https://dellivery-ndr-rescue.onrender.com`.
- **Vercel project settings:** set the project root to `frontend`, use `npm ci` to install, `npm run build` to build, and `dist` as the output directory. `frontend/vercel.json` sends `/api`, `/health`, and `/ready` to the target backend before applying the SPA fallback. The rewrite configuration was JSON- and order-validated locally; it has not been deployed.
- **Budget:** `$0/month` maximum, free tier only. Render's [free web services](https://render.com/docs/free) spin down after 15 minutes idle and take about a minute to wake; Render says free instances are not for production. Neon Free has usage limits, scales to zero, and provides no uptime SLA. Free-tier usage can suspend or limit services; uninterrupted public availability through January 31 is not guaranteed.
- **Public cloud deployment is NOT yet executed.** The Neon project/database are provisioned and verified, but Render and Vercel services have not been created. Render/Vercel credentials or account access are unavailable in this environment. The Docker daemon is unavailable, so container builds and local Compose startup could not be exercised.
- Vercel's [Hobby plan](https://vercel.com/docs/plans/hobby) can host the static frontend for free, but does not solve backend availability or persistent database requirements.
- **Neon Free database:** Project `cool-dew-35818092`, database `dellivery`, PostgreSQL 16, Singapore region `aws-ap-southeast-1`, branch `main` (`br-round-queen-bio32x2k`), 0.25 CU. Free plan limits include 1 GB/project storage, 100 compute-hours/project/month, 5 GB egress/project/month, five-minute scale-to-zero, and no uptime SLA. It is a persistence option, not an always-on production guarantee. See [Neon plans](https://neon.com/docs/introduction/plans.md) and [scale to zero](https://neon.com/docs/introduction/scale-to-zero.md).
- Neon pooled runtime and direct migration connections were verified using the existing async SQLAlchemy/asyncpg driver. Alembic reached head `4d7e9a1c6b30`; encryption persistence, credential encryption, tenant isolation, and database integration tests passed. A manual recovery snapshot was created after migration and synthetic demo setup. Credential URLs remain outside the repository in a local session-managed file; the root `.env` was preserved and still points to local development settings. Configure deployment secrets directly in the hosting provider; never copy them into Git.
- The Vercel static-site config [frontend/vercel.json](../frontend/vercel.json) proxies `/api`, `/health`, and `/ready` to the requested Render hostname, then provides the Vite SPA fallback. The `onrender.com` hostname remains subject to availability and no service exists there yet.
- [render.yaml](../render.yaml) defines two Singapore Free services: the mock and the backend. The backend is configured to use the mock for isolated demo mode, with live LLM chat disabled. The mock image copies only the synthetic mock implementation; the local 2,000-record dataset is ignored by Git and excluded from Docker build contexts. Confirm the actual mock hostname and update `TMS_MOCK_URL` if Render assigns a different URL.
- Official TMS sandbox (`https://d1koyi9gmfyw6w.cloudfront.net/`) remains **BLOCKED**: DNS resolution currently returns no service address. Do not set `TMS_USE_MOCK=false` for an evaluation run until official endpoint responses are verified.
- The webhook receiver stores encrypted, deduplicated deliveries for contract review. It does not create shipment records until the official event envelope has been confirmed.
