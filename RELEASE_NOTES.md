# Release notes

## Prepared release checkpoint

- Added administrator/customer two-way account chat persistence and polling,
  with tenant-scoped customer conversations.
- Added a migration for account chat messages.
- Normalized generic PostgreSQL URLs to the asyncpg driver and fixed the
  backend image layout used to resolve project-relative report paths.
- Changed the frontend container install to reproducible `npm ci` and added a
  Vercel rewrite/build configuration.
- Updated Render Blueprint to route mock TMS traffic through the internal
  service host and disabled public demo mode by default.
- Replaced `.env.example` with blank placeholders and documented release,
  deployment, environment, and smoke-test gates.

## Known limits

- Official TMS integration is **BLOCKED** pending authorized sandbox
  verification; the configured deploy path is mock-only.
- Backend test failures and Ruff findings remain open. See
  `RELEASE_READINESS.md` for observed results.
- Hosted database, backup/restore, Render URL, Vercel project, and production
  security behavior have not been verified.
- No deployment, publish, or production infrastructure changes were made.
