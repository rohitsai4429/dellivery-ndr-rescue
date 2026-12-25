# Official Dellivery TMS Verification

**Checked:** 2026-12-23  
**Official base URL:** `https://d1koyi9gmfyw6w.cloudfront.net/`  
**Result:** Official live verification is **BLOCKED**. DNS returned no usable
A/AAAA address for the host, so no authenticated request or sandbox write was
made. The user has authorized isolated sandbox writes and confirmed the
dedicated key is configured locally; the official integration is still not
claimed as live-verified.

## Documentation and access

The supplied contract was used as the implementation reference. Direct
requests to the base URL and conventional documentation locations (`/docs`
and `/openapi.json`) could not be completed because DNS resolution failed.
No official response schema beyond the supplied contract was observed. In
particular, the response envelopes for NDR listing, shipment/timeline,
pincode serviceability, action responses, and webhook events remain
unconfirmed.

No tenant or synthetic NDR was created in the official service. No live
shipment actions, webhook registration, or credential authentication were
attempted because DNS is unavailable.

## Endpoint results

`VERIFIED MOCK` means covered against this repository's isolated local mock
and/or HTTP-stub tests only. It does not mean the official provider was
reached. `BLOCKED` is the current official live result.

| Contract endpoint / behavior | Mock status | Official live status | Evidence or blocker |
|---|---|---|---|
| `POST /v1/sandbox/tenants` | **VERIFIED MOCK** | **BLOCKED** | Mock creates an isolated bearer credential and replays idempotent tenant creation. Official DNS unavailable; no tenant created. |
| Bearer authentication | **VERIFIED MOCK** | **BLOCKED** | Mock requires `Authorization: Bearer …`; provider-adapter tests assert the header. No real key was used. |
| `GET /v1/ndr` open/closed, `page`, `per_page`, `next_page` | **VERIFIED MOCK** | **BLOCKED** | Local tests cover both status values, page continuation, and AWB filter. Official response envelope is unobserved. |
| `GET /v1/ndr?awb=…` | **VERIFIED MOCK** | **BLOCKED** | AWB-filtered lookup covered by mock contract test. |
| `GET /v1/shipments/{awb}` and timeline | **VERIFIED MOCK** | **BLOCKED** | Local retrieval and timeline update verified; official field names and nesting remain unconfirmed. |
| `POST /v1/shipments/{awb}/reattempt` | **VERIFIED MOCK** | **BLOCKED** | Payload mapping, repeated idempotency key, IST date bounds and Sunday rule are covered locally. No official action made. |
| `POST /v1/shipments/{awb}/address` | **VERIFIED MOCK** | **BLOCKED** | Contract payload and mock pincode validation covered. Official acceptance and resulting timeline are unverified. |
| `GET /v1/pincodes/{pincode}` | **VERIFIED MOCK** | **BLOCKED** | Mock returns a boolean `serviceable`; adapter rejects an unrecognized response shape. Official response shape is unknown. |
| `POST /v1/shipments/{awb}/payment-mode` | **VERIFIED MOCK** | **BLOCKED** | `{"mode":"prepaid"}` mapping verified; no payment-link capability is assumed. |
| `POST /v1/shipments/{awb}/rto` | **VERIFIED MOCK** | **BLOCKED** | Reason payload and local state/timeline update covered. No official action made. |
| `POST /v1/shipments/{awb}/opt-out` | **VERIFIED MOCK** | **BLOCKED** | Empty payload, idempotency and local state update covered. No official action made. |
| `POST /v1/webhooks` | **VERIFIED MOCK** | **BLOCKED** | URL-only registration payload and idempotency header covered. No public callback or official registration was available. |
| `POST /v1/sandbox/ndr` | **VERIFIED MOCK** | **BLOCKED** | Synthetic NDR creation and duplicate idempotency replay covered locally. No official event was created. |
| `429` / transient `5xx` retries | **VERIFIED MOCK** | **BLOCKED** | HTTP-stub tests verify `Retry-After`, retry and no-retry behavior. Provider behavior is not confirmed. |
| Persistent write idempotency and uncertain-action reconciliation | **VERIFIED MOCK** | **BLOCKED** | Local tests cover stable write keys and conservative status reconciliation. Official idempotency semantics/status vocabulary are unknown. |
| Inbound NDR webhook processing | **BLOCKED** | **BLOCKED** | Callback storage is tenant-scoped, encrypted and deduplicated, but unknown event payloads remain quarantined as `awaiting_contract_validation`; they do not alter shipments or message customers. |

## Sanitized local mock examples

These are illustrative shapes exercised by local mock/adapter tests, not
captured official responses. Credentials and real shipment identifiers are
intentionally omitted.

Request:

```http
GET /v1/ndr?status=open&page=1&per_page=50&awb=DLV-SYNTHETIC
Authorization: Bearer <redacted>
```

Representative mock response shape:

```json
{
  "items": [{"awb": "DLV-SYNTHETIC"}],
  "next_page": null
}
```

Mock pincode response shape:

```json
{
  "pincode": "560001",
  "valid_format": true,
  "serviceable": true,
  "simulated": true
}
```

Write payloads use the contract mappings documented in [API.md](API.md).
Mock actions require an `Idempotency-Key`; retries reuse the same persisted
key. Do not copy the synthetic values above into a live request.

## Verification commands and outcomes

- `uv run --locked pytest -q -m "not integration and not external"`:
  **102 passed, 6 deselected** (latest rerun).
- `uv run --locked ruff check app ../mock_tms tests ../scripts`: **passed**.
- Local mock readiness reported `provider=mock`, `seed_shipments=2000`,
  `simulated=true`. The local seed dataset was not inspected; it was not
  committed to Git or included in the mock deployment image.
- `uv run --locked pytest -q tests/test_tms_client_live.py` against the
  running local mock: **1 passed**.
- Mock contract, adapter retry, action mapping, webhook and reconciliation
  tests are included in the deterministic suite.
- Verification-script helper and mock contract tests: **5 passed**; script
  `--help` and Python syntax validation also passed. No live request was made
  by the script in this run.
- An earlier full backend run (before the verification/config tests were
  added) had **99 passed, 2 failed** because PostgreSQL and the mock TMS were
  unavailable. The mock-TMS test passed when rerun with its service started.
  Subsequent Neon integration verified pooled/direct connections, migrations,
  encrypted persistence, and tenant isolation; the latest Neon database test
  run reported **1 passed**.
- Playwright browser checks: **2 passed** (route-stubbed frontend portal
  flows); these do not prove backend/TMS connectivity.

The full backend run also executed four explicitly marked live Gemini
language tests using the configured local environment and reported them
passing. Those tests do not provide token-cost accounting. After explicit
authorization, a separate bounded 20-call evaluation passed 20/20 outcomes,
23/23 fields, and 5/5 safety checks; estimated model token cost was ₹0.0454.
The deterministic evaluation used no external LLM and is recorded in
[EVALUATION_REPORT.md](EVALUATION_REPORT.md).

## Prepared live verification script

The guarded runner is [verify_official_tms.py](../scripts/verify_official_tms.py).
It targets only the official base URL, uses the local `TMS_API_KEY` without
printing it, reuses persisted idempotency keys, redacts response values, and
requires explicit `--allow-writes` for synthetic NDRs and shipment actions.
The key state file is ignored by Git.

After DNS is restored, from `backend/`:

```powershell
# Read-only endpoint checks
uv run --locked python ../scripts/verify_official_tms.py

# Authorized synthetic NDR/action checks; add --create-tenant if tenant
# creation itself should be exercised. A fresh run rotates the test keys.
uv run --locked python ../scripts/verify_official_tms.py --allow-writes --new-run
```

Add `--webhook-url https://<public-callback>/...` only when a public HTTPS
callback is available and webhook registration is intended. `--create-tenant`
reports only response field names; it does not print or persist a returned
credential. Review the observed response securely, place the intended test key
in local environment configuration, then rerun the checks.

The runner validates the shapes required by the adapter and emits
`VERIFIED LIVE` only after a real successful response. Unknown shapes include
only top-level field names/types in diagnostics and stop dependent checks.
Natural 429/5xx behavior is retried by the client but is not deliberately
induced against the live service.

## Exact schema details still needed for complete live verification

No separate documentation is required to begin: the supplied contract is
implemented and the runner is ready. Once the service resolves, the runner
will inspect actual payload keys/types. If the observed schema differs, the
following exact details are needed before adapting or marking that part
verified:

- `POST /v1/sandbox/tenants`: the response field/path containing the generated
  tenant credential, to verify authentication with that newly created tenant.
- `GET /v1/ndr`: the array field containing NDR objects, the AWB field within
  each object, and the type/meaning of `next_page`.
- `GET /v1/shipments/{awb}`: the location/type of `status` and the timeline
  event array; action event/status vocabulary is needed for reconciliation.
- `GET /v1/pincodes/{pincode}`: the boolean serviceability field and any
  required envelope.
- `POST /v1/sandbox/ndr`: the field/path containing the new synthetic AWB.
- Webhook: actual `ndr.created` envelope fields and any documented delivery
  authentication/signature behavior. Until confirmed, deliveries stay
  quarantined and are not processed.

## Remaining blockers

1. Restore DNS/network access to the official sandbox; sandbox writes are
   authorized and the dedicated key is configured locally.
2. Provide a public HTTPS callback URL to test live registration. Confirm the
   official NDR event envelope before mapping deliveries into shipment state
   or customer messages.
4. Start PostgreSQL to run database/migration integration checks. Docker was
   unavailable in this run.
5. Reconcile all assumed provider response fields and action-status vocabulary
   against observed official responses before marking any endpoint
   `VERIFIED LIVE`.
