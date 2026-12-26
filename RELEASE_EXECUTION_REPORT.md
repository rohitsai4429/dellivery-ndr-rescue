# Release Execution Report

**As of:** 2026-12-26
**Decision:** Demo deployment preparation is implemented; hosted deployment and
verification remain pending. No production migration, hosted deployment, or
live TMS request has been made.

## Completed

- Implemented the Dellivery adapter and tenant-scoped encrypted provisioning,
  shipment actions, and `ndr.created` webhook processing. Verification so far
  is mocked only.
- `render.yaml` continues to select `TMS_PROVIDER=dellivery` with mock mode
  off. The separate `render.competition-demo.yaml` selects Mock TMS for
  production only with the explicit `ALLOW_PRODUCTION_MOCK_TMS=true` gate and
  demo endpoints enabled. Conflicting configurations fail closed; Dellivery
  failures do not fall back to mock.
- The frontend displays a persistent `DEMO MODE — SIMULATED TMS DATA` notice
  when Vercel's `VITE_COMPETITION_DEMO_MODE=true`; shipment rows and TMS action
  history also identify simulated data/actions.
- The Vercel proxy function reads and validates the actual Render origin from
  the server-side `API_BACKEND_ORIGIN`; no frontend/backend deployment URL is
  hardcoded in the demo configuration.
- The backend container does not run migrations at startup. Local Compose has
  a separate migration service.

## CI and local verification

- Baseline commit: `43b0c0b1c0c8874e63957154461c6d55d8f129df` on `main`;
  local `main` matched `origin/main` before these changes. The final code and
  test commit `a46ad70d2bb50e794a129b9ccf3aa14a4848d00a` was pushed to `main`;
  GitHub Actions CI run 7 passed for that exact SHA:
  <https://github.com/rohitsai4429/dellivery-ndr-rescue/actions/runs/51969514109>.
  Run 6 on the initial implementation commit exposed an environment-dependent
  legacy adapter test; its test setup was corrected and the full workflow
  passed on rerun.
- Backend Ruff passed; deterministic backend suite: **146 passed, 7
  deselected**. The production mock-mode gate is covered by the suite.
- Frontend unit tests: **10 passed**; Playwright E2E: **3 passed**; typecheck,
  lint, and production build passed. Playwright logged expected local Vite
  proxy connection-refused warnings for API routes not stubbed by those tests.
  Build emitted two existing Zod/Rollup annotation warnings.
- Alembic reports one head: `d8e4f1a6b2c9`. Both Render Blueprints parse and
  their live/demo provider settings and private Mock TMS reference validate.
  Vercel's supported JSON config routes API and health requests to the proxy
  function; the function validates the configured HTTPS origin. No remote URL
  was tested.

## Deployment status and owner inputs

Render and Vercel configurations are prepared, but no service was deployed or
externally verified. The demo Blueprint creates a separate backend and private
Mock TMS service and wires its `hostport` into `TMS_MOCK_URL`. Set Vercel
`API_BACKEND_ORIGIN` to the verified public URL for that demo backend. There
are no verified deployment URLs to report.

Before deployment, the owner must provide or verify:

- Neon `DATABASE_URL` (runtime) and `DATABASE_URL_UNPOOLED` (migration),
  confirm the intended project, and approve the backup/restore checkpoint.
- Render/Vercel project ownership, final domains, and secret-store access;
  final `CORS_ORIGINS`; SMTP and OTP configuration; tenant operations,
  fingerprint, and encryption keys.
- For live mode only, owner-confirmed HTTPS `DELLIVERY_TMS_BASE_URL`,
  `DELLIVERY_TMS_PROVISIONING_API_KEY`, and authorization for a separate
  read-only sandbox tenant key in `TMS_API_KEY`. These are not required for
  competition-demo Mock TMS mode.
- Confirmation of tenant-provisioning and API response envelopes, the
  `ndr.created` event shape, webhook retry/delivery guarantees, idempotency
  semantics, and permission to register the public callback.
- An owner-approved serialized one-off migration window and operator.

Use `render.competition-demo.yaml` for the explicitly labelled competition
demo and configure its protected values as documented in `DEPLOYMENT_GUIDE.md`.
`render.yaml` remains the separate live Dellivery configuration. Never use
mock mode as an automatic fallback after a live provider error.

## One-off database migration procedure — not executed

Migration `d8e4f1a6b2c9` adds `tenant_tms_credentials`; its parent is
`f7a1c9d2e4b6`. It is additive. The production database's current revision
has not been checked in this task.

1. **Back up and verify recovery first.** Using the owner's approved Neon
   procedure, confirm a current recovery point and restore it to a separate
   isolated branch. Verify the restore before proceeding. Do not use or
   overwrite the production database for the restore test.
2. **Confirm the target.** Securely configure `DATABASE_URL` and
   `DATABASE_URL_UNPOOLED` for the same intended Neon project; use the pooled
   URL for runtime and the direct/unpooled URL for migration. Do not print or
   commit either value. From `backend\`, run:

   ```powershell
   uv run --locked alembic heads
   uv run --locked alembic current
   ```

   Confirm the sole head is `d8e4f1a6b2c9` and the database is at the expected
   parent `f7a1c9d2e4b6`. If the live revision differs, stop and reconcile
   migration history with the owner; do not guess or stamp a revision.
3. **Apply once, with owner approval**, from `backend\`, using the configured
   direct migration URL:

   ```powershell
   uv run --locked alembic upgrade head
   ```

   Do not run this from application startup or concurrently from multiple
   replicas.
4. **Verify before starting/updating backend replicas:**

   ```powershell
   uv run --locked alembic current
   uv run --locked alembic heads
   ```

   Confirm both report `d8e4f1a6b2c9`. In an owner-approved SQL console, verify
   `SELECT version_num FROM alembic_version;` returns that revision and
   `SELECT to_regclass('public.tenant_tms_credentials');` returns the table.
5. **Rollback/recovery:** If the application release fails after a successful
   migration, roll back the application version and leave the additive table
   in place. Do not run `alembic downgrade`: it drops the credential table and
   any data written to it. If the migration fails or schema state is
   inconsistent, stop traffic changes, inspect the Alembic revision and table
   state, and follow the verified backup procedure to restore into a separate
   branch. Any production restore or traffic switch requires separate owner
   approval.

## Authorized TMS smoke test — not run

Configure these values only in an approved secret store or ignored local
environment file: `DELLIVERY_TMS_BASE_URL` (owner-confirmed HTTPS URL),
`TMS_API_KEY` (authorized sandbox tenant key), `TMS_PROVIDER=dellivery`, and
`TMS_USE_MOCK=false`. Tenant creation additionally requires
`DELLIVERY_TMS_PROVISIONING_API_KEY`.

After the owner confirms the response/event assumptions and explicitly
authorizes the check, run from `backend\`:

```powershell
uv run --locked python ..\scripts\verify_official_tms.py
```

This is read-only by default. Synthetic writes, a new idempotency run, tenant
creation, and webhook registration require separate explicit authorization
and the corresponding runner flags. No smoke-test command was run against the
provider.

## Final submission readiness

**Hosted release pending.** Local verification passed; remote CI for the
final commit will be recorded after push. The production database migration
still requires verified backup/restore and documented owner approval; official
live TMS verification is pending owner inputs; and Render/Vercel services,
deployed health checks, and frontend-to-backend connectivity are not
verified. Do not claim deployment complete.
