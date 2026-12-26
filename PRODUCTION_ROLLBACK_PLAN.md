# Production Rollback Plan

Rollback is an owner-operated action after production approval. Do not use a
database reset or overwrite a working database as a rollback.

## Application rollback

1. Declare the incident, capture deployment IDs, timestamps, sanitized logs,
   health, migration head, and database recovery point.
2. Stop further rollout or traffic promotion.
3. Roll Render backend to the last known-good deploy using the Render deploy
   history/rollback controls. Roll Cloudflare Pages to the last known-good
   deployment using its deployment rollback controls.
4. Confirm `/health`, `/ready`, login, customer portal, and tenant-scoped
   operations behavior on the restored app version.
5. Keep the database untouched unless data recovery is separately approved.

## Database compatibility and recovery

- Prefer backward-compatible expand/migrate/contract migrations so the prior
  application can run against the new schema.
- Do not automatically run `alembic downgrade` for a production incident.
  A downgrade can lose data and is not validated as a rollback path.
- If data corruption requires recovery, restore a Neon point-in-time or
  approved backup into a new isolated database first. Validate schema, counts,
  tenant isolation, encrypted-field readability, and application smoke tests.
- Switching application traffic to a recovered database is a separate,
  explicitly approved change. Preserve the original database and evidence
  until recovery is accepted.
- Restore requires the corresponding Fernet keyring and tenant fingerprint
  key; do not rotate/delete them during an incident.

## Readiness gaps

The actual Cloudflare Pages/Render rollback controls and owner permissions
have not been verified. No hosted backup/PITR recovery was run. Recovery time
and data-loss window have not been measured; proposed RPO/RTO are recorded in
[PRODUCTION_DATABASE_RECOVERY.md](PRODUCTION_DATABASE_RECOVERY.md).
