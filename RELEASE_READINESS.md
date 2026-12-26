# Release readiness audit

**Decision: NOT READY for production.** No deployment was performed.

## Audit evidence

- Local PostgreSQL answered direct SQL queries on 2026-12-26: PostgreSQL 16.16,
  database `dellivery`, 15 public tables, 23 customers, 147 shipments, and 6
  customer chat messages. The database reports Alembic revision
  `e1f2a3b4c5d6` (head). Counts are database-wide and do not establish hosted
  production contents.
- Frontend typecheck passed. Frontend unit tests passed (5 tests). Production
  build passed with dependency annotation warnings and a 916.16 kB minified JS
  chunk warning.
- Backend full test run before the test-date correction: **128 passed, 4
  failed**. The failures were four affirmation cases whose helper selected a
  Sunday delivery date (which application validation correctly rejects). The
  test fixture now chooses the next valid weekday.
- Backend deterministic run after that correction:
  `pytest -q -m "not integration and not external"` — **126 passed, 6
  deselected**.
- Backend Ruff `ruff check app tests` — **passed**. Ruff across
  `app migrations tests` still reports 26 findings, primarily legacy
  migration typing/import style.
- `alembic current` connected to PostgreSQL successfully and reported
  `e1f2a3b4c5d6 (head)`.
- Docker CLI reports server version 29.6.2. Container builds and Compose
  startup were not run in this audit.
- A non-destructive local custom-format PostgreSQL dump was created in the
  system temp directory (242,786 bytes); `pg_restore --list` accepted the
  archive. A restore was not attempted. Hosted backup retention and restore
  access remain unverified.

## Critical blockers

1. The official TMS integration remains **BLOCKED** pending authorized
   end-to-end verification. The checked-in Render Blueprint deliberately
   targets the mock TMS; do not claim official operation.
2. Backend test failures and non-clean Ruff results need triage and a passing
   deterministic test run before release.
3. There is no verified hosted database, Render service, Vercel project, public
   URL, production migration state, or production backup/restore evidence.
4. The Vercel rewrite points at the expected Render hostname. It must be
   checked against the actual service domain before deployment.
5. Authentication rate limiting is process-local. It is not shared across
   multiple backend instances; use one instance or a shared rate-limit store
   before scaling. Customer registration/OTP abuse controls need separate
   production review.

## Security review

- Operator and customer sessions use signed tokens in HttpOnly, SameSite=Lax
  cookies. `SESSION_COOKIE_SECURE` is configurable and must be `true` behind
  production HTTPS.
- CORS is credentialed and uses configured origins. Configure exact HTTPS
  frontend origin(s); do not use a wildcard.
- Tenant access is carried through signed session tenant/customer identifiers
  and tenant-scoped database queries. Production tenant keys and fingerprint
  and encryption keys must be set and stable. The final hosted isolation test
  has not been run.
- Login rate limiting exists but is in-memory and per process. No distributed
  limiter or deployment-level abuse control was verified.
- Health endpoints are `/health` (process) and `/ready` (database check).
- Do not enable evaluation endpoints or live demo mode until their exposure,
  synthetic data, and credential boundaries have been reviewed for the target
  environment.
- Do not put credentials in the frontend bundle or commit `.env` files.

## Database and persistence

Local PostgreSQL connectivity, migration head, and existing rows were verified
without changing or deleting data. Local database persistence has previously
been exercised manually, but this audit did not restart PostgreSQL or perform
a dump/restore cycle. Configure provider-managed backups, retention, access,
and a restore rehearsal before production.

Runtime SQLAlchemy uses `pool_pre_ping=True` and its async engine pool defaults;
Alembic uses the unpooled URL when configured. Capacity and pool limits need
validation against the selected database plan and instance count.

## Required next gates

1. The deterministic safety tests and app/test Ruff pass; investigate the
   legacy migration lint findings and run the six excluded integration/external
   tests only in an approved environment.
2. Build and start both Docker images locally; run migration/readiness checks
   using a disposable database.
3. Create/provision hosted services only after approval, then verify URLs,
   secrets, cookie behavior, database migration state, backups, and tenant
   isolation.
4. Verify official TMS integration with an authorized sandbox; otherwise keep
   the release clearly marked mock-only.
5. Execute `FINAL_SMOKE_TEST.md` against the approved target.
