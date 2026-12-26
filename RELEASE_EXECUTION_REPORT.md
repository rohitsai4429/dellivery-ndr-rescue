# Release Execution Report

**As of:** 2026-12-26 16:22 IST
**Decision:** NOT READY for production or final submission. No deployment or
live TMS request has been made.

## Completed

- Implemented the Dellivery adapter and tenant-scoped encrypted provisioning,
  shipment actions, and `ndr.created` webhook processing. Verification so far
  is mocked only.
- Render explicitly selects `TMS_PROVIDER=dellivery` with mock mode off.
  Local configuration and CI explicitly select the mock. Production startup
  rejects mock mode and fails closed when the Dellivery URL is missing or
  invalid; it does not silently fall back.
- The workflow uses `npm ci`; the smoke runner and deployment docs require an
  owner-confirmed TMS URL and make no hostname assumption.
- The backend container does not run migrations at startup. Local Compose has
  a separate migration service.

## CI and local verification

- Latest visible remote GitHub Actions run: [CI run #4](https://github.com/rohitsai4429/dellivery-ndr-rescue/actions/runs/51933563047)
  passed all three jobs (backend, frontend, hygiene) for commit
  `7af5488f3e27aef2d9c1281a5f912badb0206db6`. This run predates the current
  release changes; those changes have not been pushed, so they have no remote
  CI result yet.
- Local backend Ruff passed; deterministic backend tests: **141 passed,
  7 deselected**; focused TMS tests: **33 passed**; smoke-runner tests:
  **4 passed**.
- Frontend `npm ci`, typecheck, lint, **5 tests**, and production build passed.
  Build emitted two existing Zod/Rollup annotation warnings.
- Current source has one Alembic head: `d8e4f1a6b2c9`. Deployment YAML and
  Vercel JSON parse successfully.

## Deployment status and owner inputs

Render and Vercel configurations are prepared, but no service was deployed or
externally verified. The Vercel rewrite targets
`https://dellivery-ndr-rescue.onrender.com`; this is configuration, not a
verified deployment URL. There are no verified production URLs to report.

Before deployment, the owner must provide or verify:

- Neon `DATABASE_URL` (runtime) and `DATABASE_URL_UNPOOLED` (migration),
  confirm the intended project, and approve the backup/restore checkpoint.
- Render/Vercel project ownership, final domains, and secret-store access;
  final `CORS_ORIGINS`; SMTP and OTP configuration; tenant operations,
  fingerprint, and encryption keys.
- Owner-confirmed HTTPS `DELLIVERY_TMS_BASE_URL`,
  `DELLIVERY_TMS_PROVISIONING_API_KEY`, and authorization for a separate
  read-only sandbox tenant key in `TMS_API_KEY`.
- Confirmation of tenant-provisioning and API response envelopes, the
  `ndr.created` event shape, webhook retry/delivery guarantees, idempotency
  semantics, and permission to register the public callback.
- An owner-approved serialized one-off migration window and operator.

With no official TMS URL/credentials, the production Blueprint intentionally
does not switch to mock; startup fails closed. The checked-in example and CI
select mock explicitly for local/test use. A publicly hosted mock demo would
need a separately approved non-production configuration.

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

**Blocked.** Local mocked checks pass, but remote CI has not evaluated the
current changes, the production database migration has not been authorized or
run, official TMS live verification is pending owner inputs, and Render/
Vercel services and URLs have not been verified.
