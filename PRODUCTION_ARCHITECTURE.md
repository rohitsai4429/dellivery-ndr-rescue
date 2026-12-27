# Production Architecture

## Intended topology

```text
Browser
  └─ Vercel Hobby React/Vite origin
       ├─ static SPA routes → Vercel static hosting
       └─ /api/*, /health, /ready → Vercel Edge proxy → Render FastAPI
                                                      ├─ Neon PostgreSQL
                                                      ├─ optional live AI
                                                      └─ Dellivery or in-process mock TMS
```

The selected deployment uses same-origin relative API paths. Vercel supports
either the repository root (`vercel.json` plus `api/proxy/[...path].ts`) or
`frontend` (`frontend/vercel.json` plus
`frontend/api/proxy/[...path].ts`) as its Root Directory. Both rewrite
`/api`, `/api/*`, `/health`, and `/ready` through thin Edge Function
entrypoints backed by one shared proxy implementation. The proxy requires a
bare HTTPS `API_BACKEND_ORIGIN`, preserves session cookies and upstream
response behavior, and fails closed on errors. The Cloudflare Pages
Functions under `frontend/functions/` remain a separately documented
alternative, not a dependency of the selected Vercel path. Production remains
unverified until the new configuration is deployed and the live API routes
are verified.

`TMS_PROVIDER` selects the TMS adapter. The live Render Blueprint selects the
Dellivery adapter with mock mode disabled; the separate free competition-demo
Blueprint selects Mock TMS over an in-process ASGI transport and forces
synthetic-only records. It creates no separate Mock TMS service and needs no
`TMS_MOCK_URL`. Production mock startup requires this explicit configuration
plus the demo gate. `DELLIVERY_TMS_BASE_URL` remains owner-supplied and no
hostname is embedded. The Dellivery adapter is contract-tested with mocked
HTTP only; there has been no live provider verification. See
[OFFICIAL_TMS_INTEGRATION_STATUS.md](OFFICIAL_TMS_INTEGRATION_STATUS.md).

The competition demo disables live LLM traffic and uses the deterministic
workflow; no paid AI provider is required for the simulated demo.

## Runtime and persistence

- FastAPI container: `backend/Dockerfile`, port from Render's `PORT` (fallback
  8000), Uvicorn, access logs disabled.
- Database: PostgreSQL. `DATABASE_URL` is the runtime connection. For Neon,
  `DATABASE_URL_UNPOOLED` is intended for migrations; Neon TLS is enabled by
  `backend/app/core/database.py` when the host ends in `.neon.tech`.
- The backend container starts Uvicorn without applying migrations. Local
  Compose has a dedicated one-shot migration service. Render Free has no
  one-off jobs or shell access; run a migration only from an owner-controlled
  operator environment after backup/restore verification and approval.
- `/health` checks process health. `/ready` checks database connectivity and
  reports TMS mode. The in-process mock is not exposed as a separate HTTP
  service; `/ready` never calls an external mock host.
- Neon Free provides bounded compute/storage/egress and short change history.
  Render Free services sleep, use ephemeral local storage, and do not provide
  uptime guarantees. Only Neon is used for persistent app data.
- Conversation/action JSON and stored TMS credentials use application-level
  Fernet encryption. Database-provider encryption, backup encryption, and
  restore access are separate operational controls that still need account
  confirmation.

## Release gates

1. Supply the owner-confirmed Dellivery sandbox URL and authorized credentials;
   verify assumed response schemas and contract-test the adapter against the
   authorized sandbox.
2. Verify provider billing, model access, quotas, and an approved bounded test
   before enabling live AI.
3. Confirm Neon connection strings, backup/PITR plan, recovery objectives, and
   restore access without touching production data during validation.
4. Confirm free-tier quota/cold-start expectations, migration approval, and
   trusted-proxy behavior.
5. Supply final domains and secret values in provider dashboards, then run the
   acceptance plan in [PRODUCTION_ACCEPTANCE_TESTS.md](PRODUCTION_ACCEPTANCE_TESTS.md).

No production deployment has been performed.
