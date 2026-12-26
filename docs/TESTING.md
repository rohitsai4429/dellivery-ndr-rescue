# Testing

> Historical run record. Use the root `RELEASE_READINESS.md` for current
> release audit results. Historical hosted database statements below do not
> establish current provider state.

Deterministic tests use mocks. Tests marked `integration` require the local
PostgreSQL database or a running local mock TMS. Tests marked `external` call a
third-party provider and may incur costs.

## Current validation results (final release run: 2026-12-24)

| Check | Result |
|---|---|
| Deterministic backend suite | **123 passed, 6 deselected** (includes 14 multi-LLM fallback + 2 login rate-limiter tests) |
| Ruff (`app`, `mock_tms`, `tests`, `scripts`) | **All checks passed** |
| Local mock TMS readiness | **Passed**; started on port 8001, loaded 2,000 local seed records |
| Mock-TMS integration test | **1 passed** (0.37s) with local mock running on port 8001 |
| Unrestricted backend suite (sandbox) | **107 passed, 6 failed** (local PostgreSQL on 5433 offline, mock TMS stopped, 4 external Gemini tests blocked in sandbox) |
| Frontend unit tests | **5 passed** (`src/App.test.tsx`) |
| Frontend TypeScript check | **Passed** (`npm run typecheck`) |
| Frontend production build | **Passed**, with large-chunk warning (877.50 kB minified JS, 246.86 kB gzip) |
| Playwright | **3 passed** (`e2e/portals.spec.ts`); APIs are route-stubbed, not live backend integration proof |
| 300-case deterministic evaluation | **300/300 outcomes, 370/370 fields, 70/70 safety**; p50 29.476 ms, p95 43.064 ms; 0 external LLM calls (rerun 2026-12-24T21:27:22+05:30) |
| Bounded live Gemini evaluation (historical) | **20/20 outcomes, 23/23 fields, 5/5 safety**; 20 calls, 3 transient errors safely caught by fallback; estimated model token cost ₹0.0454 |
| Neon database integration (previously verified) | **Passed**; runtime pooled and direct connections verified, Alembic migration at `4d7e9a1c6b30`, encrypted JSON/credential persistence, tenant isolation, and synthetic demo reload |

The unrestricted backend run also executed four `external` multilingual
Gemini tests; they passed but do not report token usage, so their cost is not
included in the bounded-run estimate. A later 20-call evaluation was run after
explicit authorization. The 20-case corpus contains English, Hinglish, and
Hindi; the first 20 rows do not include Tamil.

The frontend dependency installation reported 9 npm advisories (3 moderate,
3 high, 3 critical). Dependency audit remediation was not part of this
integration task; review before production deployment.

The Neon database integration and migrations have been verified; the local
development `.env` remains unchanged. Official TMS connectivity remains blocked
by DNS; see
[OFFICIAL_TMS_VERIFICATION.md](OFFICIAL_TMS_VERIFICATION.md).

## Reproducible commands

```powershell
uv run pytest -q -m "not integration and not external"
uv run pytest -q -m integration
uv run pytest -q -m external
uv run ruff check app ../mock_tms tests ../scripts
uv run python ../evaluation/run_eval.py --mode deterministic
uv run python ../evaluation/run_eval.py --mode live --limit 20 --max-llm-calls 20

# After official DNS access is restored; requires TMS_API_KEY in root .env.
# Writes are gated and the script records persistent idempotency state locally.
uv run python ../scripts/verify_official_tms.py --allow-writes --new-run

# From frontend/
npm test
npm run typecheck
npm run build
npm run test:e2e
```

`EVALUATION_CREDENTIAL_ENCRYPTION_KEY` must be a persistent Fernet key when
running end-to-end evaluation conversations. Never log the key or the
`tms_api_key` request field.

Operations endpoints require `X-Operations-Key` with a unique, tenant-scoped
credential configured in `OPERATIONS_TENANT_KEYS`. Before rotating encryption
keys, configure the JSON keyring with the active key first, preserve the
`TENANT_FINGERPRINT_KEY`, and apply the sensitive-data migration online. Do not
retire older keys until the backfill completes.
