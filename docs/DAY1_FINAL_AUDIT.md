# Day 1 Final QA and Security Audit

## Executive summary

The audit fixed unsafe confirmation handling, several general multilingual
intent/slot gaps, opt-out enforcement, credential handling, tenant-scoped
brand configuration, and unsafe retries of uncertain TMS writes. The local
deterministic conversation corpus now passes 300/300. Deterministic tests and
Ruff pass.

The work is **not production-verified**: the configured PostgreSQL endpoint and
local mock TMS were unavailable, Gemini returned HTTP 503, and official TMS
integration remains blocked. No official TMS write or online migration was
performed.

## Evidence

| Check | Result | Evidence |
|---|---|---|
| Deterministic backend tests | **71 passed, 6 deselected** | `uv run pytest -q -m "not integration and not external"` |
| Local deterministic conversation corpus | **300/300 (100%)** | `evaluation/run_smoke.py`; English 94/94, Hinglish 88/88, Hindi 69/69, Tamil 49/49 |
| NDR reasons | **All five covered, 300/300** | Address 70/70, unreachable 101/101, refused 45/45, future request 47/47, COD not ready 37/37 |
| Ruff | **Passed** | `uv run ruff check app ../mock_tms tests`; new migration checked separately |
| Diff whitespace check | **Passed** | `git diff --check` |
| Alembic graph | **One head: `3ab72ed0c614`** | `uv run alembic heads` |
| Migration SQL | **Offline upgrade and downgrade scripts compiled** | Head is `3ab72ed0c614`; sensitive-data backfill requires a live DB and is not executed by offline compilation |
| Online database integration | **Blocked** | Configured `127.0.0.1:5433` refused connections; PostgreSQL service listens on 5432. The service and unrelated port were left unchanged. |
| Local TMS integration | **Blocked** | No listener on configured mock port 8001; `2` integration tests failed to connect. |
| Gemini live check | **Unavailable** | A live test returned HTTP 503; no further test run was initiated. |
| Official TMS | **BLOCKED / UNVERIFIED** | Prior hostname resolution failure; official contract and idempotency semantics remain unverified. |
| Secret/raw-data review | **No matching hard-coded key patterns** | Scan of app, tests, mock service, and docs; `git ls-files datasets` lists only `.gitkeep`. |

The smoke dataset is local and is intentionally not tracked. Reproducing the
300-case result requires the authorized local file
`datasets/sample_conversations.jsonl`.

## Defects fixed

- Confirmation is now exact and normalized; explicit negative language wins,
  and parsing a requested date/slot happens before confirmation handling.
- Corrected relative-date order and expanded common romanized Hindi, Hindi,
  and Tamil forms for address corrections, UPI/prepaid, RTO, abuse, and
  off-topic redirects. Partial address/pincode data is retained across turns
  and cannot be confirmed until required fields validate.
- STOP is evaluated before human-takeover and processing-busy paths, persisted
  locally immediately, and cancels queued reminders. A failed TMS opt-out sync
  does not undo the local opt-out.
- Empty explicit TMS credentials fail closed rather than falling back to the
  global TMS key. Evaluation credentials are encrypted at rest and tenant
  identifiers use a keyed fingerprint.
- Brand names and policy are now tenant-scoped; the migration clones legacy
  shared brand configuration per associated tenant rather than sharing policy.
- Reminder attempts have a unique conversation/ordinal constraint and
  row-locked due processing. Startup recovers stale work. Human takeover,
  reply, and resume endpoints require the operations key.
- Action writes use persistent idempotency and shipment-level active-action
  guards. An uncertain write is never automatically replayed: operations can
  check the remote shipment state and only mark the action complete when that
  state reflects the requested result.
- Eval endpoint input validation and exact response shapes are covered by
  tests. Human replies are masked before storage.
- Operations API keys map to a single tenant and every operations query or
  resource lookup is tenant-scoped. Cross-tenant resource access returns 404.
- Conversation state, TMS action payloads, and action responses use encrypted
  JSON storage. Credential decryption supports an ordered keyring; tenant
  fingerprints can retain a stable dedicated key during encryption-key
  rotation.
- The new sensitive-data migration re-encrypts existing conversation state,
  action payloads/responses, and stored TMS credentials. It has only been
  compiled offline; no live backfill was performed.

## Security findings and residual risk

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟠 HIGH | `backend/app/integrations/tms_client.py` | 15-17 | **Fixed:** an explicitly empty evaluation key could otherwise inherit the global TMS credential; explicit empty keys now raise. | 9/10 |
| 2 | 🟡 MEDIUM | `backend/app/agents/nodes.py` | 264-278 | **Fixed:** substring-style affirmation could authorize despite a negative statement; rejection now precedes exact affirmative matching. | 9/10 |
| 3 | 🟡 MEDIUM | `backend/app/models/entities.py` | 29-39 | **Fixed in code, migration unverified online:** globally shared brand configuration could cross tenant boundaries; brand uniqueness and lookup are tenant-scoped. | 8/10 |
| 4 | 🟡 MEDIUM | `backend/app/main.py` | 125-136; operations routes | **Fixed in code:** the global key was replaced by unique tenant-scoped operations credentials; operations queries and resource lookups filter by the authenticated tenant. | 9/10 |
| 5 | 🟡 MEDIUM | `backend/app/models/entities.py` | 72, 128-129 | **Fixed for new writes; existing rows pending migration:** conversation state, action payloads, and action responses are encrypted at rest. The live backfill has not run. | 9/10 |
| 6 | 🟡 MEDIUM | `backend/app/core/credentials.py` | 18-110 | **Fixed in code; rotation not exercised live:** keyring decryption, active-key encryption, and a stable tenant-fingerprint key are supported; the migration backfill remains unverified. | 8/10 |

Additional deployment limitations:

- Reminder rows and human replies are persisted, not delivered. There is no
  outbound messaging provider; do not represent a queued reminder as sent.
- The deterministic turn processor works; a compiled LangGraph workflow is
  absent.
- Enabling evaluation endpoints requires a persistent Fernet keyring. A
  rotation must preserve `TENANT_FINGERPRINT_KEY` and complete the online
  backfill before old encryption keys are retired.
- Operators must provision a unique, high-entropy key for each tenant in
  `OPERATIONS_TENANT_KEYS`; tenant fingerprints must match the database values.
- Downgrading the sensitive-data migration decrypts conversation state and
  action payloads/responses back to plaintext for compatibility; do not
  downgrade production without an approved data-handling plan.
- Uncertain action reconciliation relies on the TMS read endpoint and
  recognized shipment fields. Unmatched writes remain uncertain for manual
  review. The official endpoint contract is not verified.

## Tomorrow's priorities

1. Restore the intended local PostgreSQL endpoint on port 5433 (or explicitly
   configure the intended database), configure the persistent keyring and
   tenant keys, apply migrations including the sensitive-data backfill, and
   run DB-backed tests for reminder deduplication/restart/cancellation, STOP,
   takeover/resume, and concurrent confirmation.
2. Start the local mock TMS and exercise the full HTTP-to-database flow,
   including lost responses and read-only reconciliation of uncertain writes.
3. Decide whether additional within-tenant operator identities or permission
   tiers are required beyond one tenant-scoped operations key.
4. Define retention and key-custody policies for encrypted address/pincode
   fields and verify the live backfill before considering protection complete.
5. Verify the official TMS contract, especially idempotency and state
   reconciliation, before unblocking official integration.
6. Retry live LLM evaluation only when the provider is available and the
   external call is authorized; add a compiled graph only if required by the
   product contract.
