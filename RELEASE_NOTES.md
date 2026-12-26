# Release notes

## Vercel deployment support restored

- Restored Vercel Hobby as the selected frontend deployment target with Vite
  build settings and a same-origin Edge proxy using the shared HTTPS-validated
  backend proxy.
- Kept Cloudflare Pages as a separate documented alternative and retained the
  Render, Neon, Brevo, and in-process synthetic Mock TMS configuration.
- No deployment, hosting resource, billing change, or production migration was
  performed.

## Cloudflare Pages and Brevo preparation

- Replaced the Vercel proxy deployment path with Cloudflare Pages Functions
  for same-origin `/api`, `/health`, and `/ready` routes. The runtime backend
  origin remains HTTPS-validated and is not exposed as a frontend build value.
- Added an optional Brevo HTTPS transactional OTP provider. Provider
  selection is explicit and fail-closed; SMTP and auth behavior are not
  weakened.
- Updated the free-only deployment guide for Cloudflare Pages, Render, Neon,
  and Brevo. No hosting resources or production migrations were executed.

## Prepared release checkpoint

- Added administrator/customer two-way account chat persistence and polling,
  with tenant-scoped customer conversations.
- Added a migration for account chat messages.
- Normalized generic PostgreSQL URLs to the asyncpg driver and fixed the
  backend image layout used to resolve project-relative report paths.
- Moved login failure windows to PostgreSQL with per-key advisory locking and
  hashed identifiers; added an Alembic migration and two-process verification.
- Split frontend routes into lazy chunks, reducing the largest emitted bundle
  below the previous monolithic bundle size.
- Changed the frontend container install to reproducible `npm ci` and added a
  Vercel rewrite/build configuration at that earlier checkpoint; this path has
  since been removed in favor of Cloudflare Pages Functions.
- Updated the Render Blueprint to select the Dellivery provider with mock mode
  disabled and public demo mode off. The owner-supplied sandbox URL is still
  required.
- Added the Dellivery contract adapter, explicit tenant provisioning with
  encrypted tenant credentials, and tenant-associated `ndr.created` webhook
  processing. These paths are covered by mocked tests only; no live provider
  request or deployment has been performed.
- Replaced `.env.example` with blank placeholders and documented release,
  deployment, environment, and smoke-test gates.

## Known limits

- Official TMS live verification remains **BLOCKED** pending the owner-
  confirmed base URL, authorized credentials, response-schema confirmation,
  and an approved sandbox smoke test.
- Hosted database, backup/restore, Render URL, Vercel project, and production
  security behavior have not been verified.
- No deployment, publish, or production infrastructure changes were made.
