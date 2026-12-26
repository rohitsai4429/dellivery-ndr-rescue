# Production Architecture

## Intended topology

```text
Browser
  └─ Vercel React/Vite origin
       ├─ static SPA routes → Vercel asset hosting
       └─ /api/*, /health, /ready → Render FastAPI service
                                      ├─ Neon PostgreSQL
                                      ├─ Gemini → Groq → deterministic fallback
                                      └─ TMS adapter (Dellivery or local mock)
```

The browser uses same-origin relative `/api` paths. `frontend/vercel.json`
routes API and health requests through a Vercel Function, which forwards them
to the HTTPS origin supplied through `API_BACKEND_ORIGIN`; no backend URL is
hardcoded. The proxy keeps browser session cookies on the Vercel origin.
Final Vercel domains, Render service ownership, and actual hosted behavior
have not been verified.

`TMS_PROVIDER` selects the TMS adapter. The live Render Blueprint selects the
Dellivery adapter with mock mode disabled; the separate competition-demo
Blueprint explicitly selects Mock TMS. `DELLIVERY_TMS_BASE_URL` remains an
owner-supplied value and no hostname is embedded. Local development and tests
can also use the mock. The Dellivery adapter is contract-tested with mocked
HTTP only; there has been no live provider verification. See
[OFFICIAL_TMS_INTEGRATION_STATUS.md](OFFICIAL_TMS_INTEGRATION_STATUS.md).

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
- The backend container starts Uvicorn without applying migrations. Local
  Compose has a dedicated one-shot migration service. Render Free requires an
  owner-operated serialized one-off migration before backend startup; that
  procedure must be approved and verified before release.
- `/health` checks process health. `/ready` checks database connectivity and
  reports TMS mode. Render's Blueprint uses `/ready` for the backend and
  `/health` for the mock.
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
4. Resolve Render plan/migration execution and trusted-proxy behavior.
5. Supply final domains and secret values in provider dashboards, then run the
   acceptance plan in [PRODUCTION_ACCEPTANCE_TESTS.md](PRODUCTION_ACCEPTANCE_TESTS.md).

No production deployment has been performed.
