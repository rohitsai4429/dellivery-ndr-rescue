# Production Deployment Guide (Preparation Only)

**Do not execute this sequence until the owner approves deployment.** The
current application is not production ready; this guide is a gated plan.

## Preconditions

- Close the blockers in [FINAL_PRODUCTION_READINESS.md](FINAL_PRODUCTION_READINESS.md).
- Confirm the actual Vercel project/domain and Render service/hostname in the
  relevant owner accounts. Current `dellivery-ndr-rescue.onrender.com` is only
  a configured assumption.
- Supply the TMS-owner-confirmed `DELLIVERY_TMS_BASE_URL` and
  `DELLIVERY_TMS_PROVISIONING_API_KEY`; complete authorized sandbox contract
  tests. The hostname and official response/webhook schemas are not yet
  verified, so no live TMS claim is made.
- Verify Neon project, region, plan, pooled runtime URL, unpooled migration
  URL, backup/PITR retention, and an isolated restore drill.
- Render is currently Free. It has no automatic pre-deploy migration command
  configured; the owner must run and verify one serialized migration against
  the unpooled URL before deployment. Do not start multiple replicas until
  that one-off procedure is available and tested.
- Get approved bounded-test budgets/access for Gemini and Groq; keep live AI
  disabled until then.

## Proposed release sequence

1. Review the exact commit and clean working tree; build artifacts from the
   approved commit.
2. Verify/rotate secrets and configure the names in
   [PRODUCTION_ENVIRONMENT_CHECKLIST.md](PRODUCTION_ENVIRONMENT_CHECKLIST.md)
   using provider secret stores only.
3. Create and verify a Neon backup/PITR recovery point using the provider's
   approved procedure.
4. Apply backward-compatible migrations once using an owner-approved,
   serialized one-off migration execution against `DATABASE_URL_UNPOOLED`.
   Verify the Alembic revision before starting backend replicas.
5. Deploy backend to Render; verify `/health`, `/ready`, database migration
   head, expected TMS mode, and sanitized logs before traffic changes.
6. Deploy frontend to Vercel; verify the configured rewrites and cookie flow
   on the actual approved domain.
7. Execute the full acceptance suite in
   [PRODUCTION_ACCEPTANCE_TESTS.md](PRODUCTION_ACCEPTANCE_TESTS.md), including
   official sandbox checks separately from local checks.
8. Enable official TMS and live AI only after the relevant gates pass and the
   owner approves their credentials/charges. The Blueprint selects Dellivery
   with mock TMS off and leaves live LLM off; missing base URL or credentials
   must be resolved before startup/provisioning.
9. Monitor errors, health, provider fallback, queue/scheduler status, and
   database saturation through the approved monitoring system.

## Commands to run only after approval

From the repository root, local artifact checks:

```powershell
cd backend
uv sync --locked
uv run --locked pytest -q -m "not integration and not external"
uv run --locked ruff check app migrations tests
cd ../frontend
npm ci
npm run test -- --run
npm run typecheck
npm run lint
npm run build
```

Run PostgreSQL integration tests only after setting both database URL
variables to a named disposable local database or isolated Neon branch. Do
not use the production URL for integration tests.

The actual deployment command depends on the owner's authenticated Render and
Vercel projects. No `render deploy`, `vercel --prod`, DNS change, or hosted
service command is authorized by this preparation task.

## Migration safety

`backend/Dockerfile` starts only Uvicorn; it does not migrate on startup.
Local Compose runs migrations through one dedicated service. Render Free
requires an owner-operated one-off migration step before the release. Use
expand/migrate/contract migrations and preserve compatibility with the
previous app version. Do not reverse a destructive migration as a rollback
shortcut.
