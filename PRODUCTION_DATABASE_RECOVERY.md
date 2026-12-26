# Production Database and Recovery Plan

## Database configuration

- Application runtime uses `DATABASE_URL`.
- `DATABASE_URL_UNPOOLED` is used for Alembic migrations when configured.
- Neon recommends pooled URLs for web applications and direct URLs for
  migrations/backups; pooled hostnames contain `-pooler`. This application
  configures that separation but does not validate that supplied values use
  the correct endpoint. [Neon connection pooling](https://neon.com/docs/connect/connection-pooling)
- `backend/app/core/database.py` normalizes PostgreSQL URLs to asyncpg,
  enables TLS for `.neon.tech` hosts, enables `pool_pre_ping`, and uses the
  SQLAlchemy async pool defaults. Pool size/overflow have not been tuned to a
  verified Neon plan or Render instance count.
- A loopback PostgreSQL 16.16 database was used for local validation. Neon
  pooled and direct URLs, TLS settings, permissions, and migration role were
  not tested in this turn.

## Evidence-backed local validation

- Clean migration: a new loopback-only database
  `dellivery_release_clean_20261226` was created. `alembic upgrade head`
  traversed all revisions to `f7a1c9d2e4b6`; verification found 16 public
  tables and 14 foreign keys. It is separate from the working source database.
- Backup restore: prior checkpoint evidence records restoring the existing
  242,786-byte custom-format backup into isolated
  `dellivery_restore_check_20261226`, without restoring over the source.
  Source/restore counts matched: 16 tables, 14 foreign keys, 23 customers,
  147 shipments, 197 conversations, 6 customer-chat messages, and migration
  head `f7a1c9d2e4b6`.
- These checks prove only local archive and local PostgreSQL behavior. They do
  not prove Neon backup/PITR access, backup age, encryption, or recovery time.

Neon documents change-history-based instant restore and configurable history
windows. Scheduled backup availability is plan-dependent; the current plans
page notes scheduled backups are unavailable on Free. The account plan and its
actual history/backup schedule are unknown and must be confirmed in the Neon
console. [Neon plans](https://neon.com/docs/introduction/plans),
[Neon instant restore](https://neon.com/docs/postgres/backup-restore/branch-restore).

## Backup procedure to approve

1. Confirm the Neon plan's automated backup retention and point-in-time
   restore window in the account console. Record exact retention and recovery
   granularity; it is currently unknown.
2. Configure scheduled encrypted logical exports to an access-controlled
   off-platform location if approved. Use custom format and a restricted
   backup role. Never store credentials in scripts or this repository.
3. Record backup timestamps, PostgreSQL version, Alembic revision, checksum,
   and completion status in monitoring without recording secrets or customer
   payloads.
4. Restore each backup into a newly named isolated database. Compare schema,
   migration version, tenant-scoped row counts, foreign keys, and sampled
   integrity checks. Do not restore over production as a test.
5. Record restore duration and validation output. Preserve the source and
   backup until the recovery owner approves cleanup.

Example commands for a future approved operator session (credentials supplied
only through the operator's secret environment):

```powershell
pg_dump --format=custom --no-owner --file="$env:BACKUP_FILE" "$env:DATABASE_URL_UNPOOLED"
pg_restore --list "$env:BACKUP_FILE"
createdb "$env:RESTORE_DATABASE_NAME"
pg_restore --no-owner --dbname="$env:RESTORE_DATABASE_URL" "$env:BACKUP_FILE"
```

Do not run these against a production target without an approved change window.
The app migration command is `uv run alembic upgrade head`; run it once against
the intended database, not concurrently from each web replica.

## RPO/RTO

Suggested initial objectives for business approval: **RPO ≤ 24 hours** and
**RTO ≤ 4 hours**. These are proposals only, not demonstrated capabilities.
Neon plan retention, backup frequency, restore duration, and operator access
must be verified before adopting or promising them. A restore drill must time
from declared incident to validated isolated service readiness.

## Open blockers

- Neon plan/PITR retention and point-in-time restore support are unverified.
- No approved off-platform backup destination, owner, or schedule is set.
- RPO/RTO targets are not approved or measured.
- Application-level Fernet decryption keys must be available during restore;
  database bytes alone are insufficient to read encrypted state.
- Tenant isolation after a Neon restore needs a tenant-scoped validation run.
