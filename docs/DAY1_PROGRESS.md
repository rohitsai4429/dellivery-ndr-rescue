# Day 1 Progress

Status labels:
- **VERIFIED**: demonstrated by an executed local check.
- **IMPLEMENTED BUT UNVERIFIED**: code exists, but an integration or external prerequisite was unavailable.
- **PARTIAL**: only part of the requirement is implemented.
- **BLOCKED**: cannot be verified until an unavailable dependency is restored.
- **PENDING**: not started.

- **VERIFIED**: 71 deterministic tests passed; Ruff passed for `backend/app`,
  `mock_tms`, backend tests, and the new encryption migration;
  `git diff --check` passed.
- **VERIFIED**: the local deterministic evaluation processed 300/300
  conversations (100%), covering all four languages and all five NDR reasons.
- **VERIFIED**: evaluation endpoint response contracts, tenant-key
  authentication, tenant-scoped operations queries, encrypted JSON round trips,
  and encryption-key rotation behavior have automated tests. The migration
  graph has one head and upgrade / downgrade scripts compile offline.
- **IMPLEMENTED BUT UNVERIFIED**: persistent reminders, startup recovery,
  takeover/reply/resume workflows, tenant-scoped brand configuration and
  operations access, encrypted persisted state/action data, TMS idempotency,
  and read-only reconciliation of uncertain writes. Live database migrations
  have not run, so existing records have not yet been backfilled.
- **BLOCKED**: online migration/database integration and local TMS integration.
  The configured database port is `127.0.0.1:5433`, which refused connections;
  no mock TMS listener was available on port 8001. The installed PostgreSQL
  service listens on 5432, not the configured target, and was not modified.
- **BLOCKED**: live Gemini verification returned HTTP 503; no further test run
  was initiated.
- **BLOCKED**: official TMS remains unverified (previous hostname resolution
  failure); do not treat its idempotency or response contract as verified.
- **PARTIAL**: reminder messages and human replies are durably recorded but
  cannot be delivered because no outbound messaging provider is configured.
- **PARTIAL**: the agent uses a deterministic turn processor; a compiled
  LangGraph workflow is not present.
