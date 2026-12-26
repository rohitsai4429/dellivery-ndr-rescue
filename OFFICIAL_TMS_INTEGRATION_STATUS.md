# Official TMS Integration Status

**Status: IMPLEMENTED FOR MOCKED VERIFICATION; LIVE INTEGRATION BLOCKED.**
No official TMS request or deployment was performed.

## Implemented against the supplied contract

- A built-in `dellivery` adapter uses Bearer authentication and the configured
  `DELLIVERY_TMS_BASE_URL`; it does not contain or infer a vendor hostname.
- Request timeout is configurable. Reads and writes use bounded transient
  retries, 429 `Retry-After` handling, and idempotency keys for every write.
- Provisioning is explicit and tenant-scoped. The returned key is stored
  encrypted, is not returned to the frontend, and a repeated request does not
  create another tenant. Provisioning uses the protected
  `DELLIVERY_TMS_PROVISIONING_API_KEY`.
- NDR pagination, shipment reads, action mappings, and webhook registration
  use the existing TMS client facade and business validator.
- Reattempt dates and slots are validated in `Asia/Kolkata` before an
  external write. `ndr.created` callbacks are token-authenticated, validated,
  deduplicated, persisted, associated with the registering tenant, and safely
  retried if provider lookup fails.
- No provider webhook signature format is assumed. The callback URL token is
  the authentication mechanism currently supported by this application.
- Production startup rejects an implicit mock/live mode. The free competition
  demo requires the explicit in-process, synthetic-only Mock TMS gate; live
  Dellivery mode still requires a configured HTTPS base URL.

## Mocked verification boundary

HTTP adapter and endpoint tests use stubs only. They verify request paths,
Bearer auth, idempotency headers, pagination, action payloads, retry behavior,
timeouts, input validation, tenant credential encryption/isolation, and
webhook retry/deduplication. These tests do **not** establish official
provider response shapes, credentials, limits, or behavior.

## Owner inputs still required

1. Confirmed HTTPS sandbox hostname for `DELLIVERY_TMS_BASE_URL`.
2. Authorized provisioning Bearer credential for
   `DELLIVERY_TMS_PROVISIONING_API_KEY`.
3. Official provisioning response schema and confirmation that the issued
   tenant credential field is `api_key`.
4. Confirmation of `ndr.created` payload fields and webhook delivery/retry
   behavior, plus permission to register the public HTTPS callback.
5. Confirmation of Idempotency-Key semantics and sandbox access for a
   separately approved smoke test.

Until these are supplied and a sandbox smoke test succeeds, do not claim a
live integration, enable production traffic, or deploy.
