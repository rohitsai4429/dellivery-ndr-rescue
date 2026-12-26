# Production Architecture

## Intended topology

```text
Browser
  └─ Vercel React/Vite origin
       ├─ static SPA routes → Vercel asset hosting
       └─ /api/*, /health, /ready → Render FastAPI service
                                      ├─ Neon PostgreSQL
                                      ├─ Gemini → Groq → deterministic fallback
                                      └─ TMS adapter (currently local mock only)
```

The browser uses same-origin relative `/api` paths. `frontend/vercel.json`
rewrites them to `https://dellivery-ndr-rescue.onrender.com`; the Render
hostname is a configuration assumption, not evidence that the intended
service exists there. The rewrite keeps browser session cookies on the Vercel
origin. Final Vercel domains, Render service ownership, and actual hosted
behavior have not been verified.

The application currently has a mock TMS service and the Render Blueprint
explicitly sets `TMS_USE_MOCK=true`. Do not represent this as an official
integration. The official TMS provider and authoritative contract are unknown;
see [OFFICIAL_TMS_INTEGRATION_STATUS.md](OFFICIAL_TMS_INTEGRATION_STATUS.md).

The backend uses Gemini as primary and Groq as secondary, followed by the
deterministic workflow. Render config leaves live LLM traffic disabled. Both
provider requests have a configurable 512-token output cap; credentials,
quotas, spending settings, and live provider behavior remain unverified.

## Runtime and persistence

- FastAPI container: `backend/Dockerfile`, port from Render's `PORT` (fallback
  8000), Uvicorn, access logs disabled.
- Database: PostgreSQL. `DATABASE_URL` is the runtime connection. For Neon,
  `DATABASE_URL_UNPOOLED` is intended for migrations; Neon TLS is enabled by
  `backend/app/core/database.py` when the host ends in `.neon.tech`.
- Startup currently runs `alembic upgrade head` in the container command.
  This was verified on one local instance, but simultaneous replicas racing
  migrations are not verified. Prefer a single pre-deploy migration step on a
  Render plan that supports it; the current Render Free Blueprint does not
  establish that release procedure.
- `/health` checks process health. `/ready` checks database connectivity and
  reports TMS mode. Render's Blueprint uses `/ready` for the backend and
  `/health` for the mock.
- Conversation/action JSON and stored TMS credentials use application-level
  Fernet encryption. Database-provider encryption, backup encryption, and
  restore access are separate operational controls that still need account
  confirmation.

## Release gates

1. Identify and contract-test the official TMS using owner-approved docs and
   sandbox permissions.
2. Verify provider billing, model access, quotas, and an approved bounded test
   before enabling live AI.
3. Confirm Neon connection strings, backup/PITR plan, recovery objectives, and
   restore access without touching production data during validation.
4. Resolve Render plan/migration execution and trusted-proxy behavior.
5. Supply final domains and secret values in provider dashboards, then run the
   acceptance plan in [PRODUCTION_ACCEPTANCE_TESTS.md](PRODUCTION_ACCEPTANCE_TESTS.md).

No production deployment has been performed.
