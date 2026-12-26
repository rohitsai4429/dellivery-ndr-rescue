# Official TMS Integration Status

**Status: BLOCKED. No official TMS calls were made.**

## What is known

- The repository calls the integration “Dellivery TMS” and configures
  `https://d1koyi9gmfyw6w.cloudfront.net/` as its base URL.
- No actual TMS vendor name, vendor-controlled API documentation, or OpenAPI
  specification is present in the repository or was identified in this
  review. The local client brief and `docs/API.md` are project-side contract
  material, not authoritative provider documentation.
- The configured hostname did not resolve to a usable A/AAAA address during
  the review. This does not prove anything about a different provider host.
- `TMSClient` has a local contract adapter for NDR listing, shipment and
  timeline retrieval, pincode checks, reattempt, address update, prepaid
  conversion, RTO, opt-out, webhook registration, and sandbox NDR creation.
  These paths are exercised by mock and HTTP-stub tests only.
- `render.yaml` enables mock mode. The hosted path is therefore mock-only as
  currently prepared.

## Required from the TMS owner

1. Provider legal/product name and official developer portal/API reference.
2. Confirmed sandbox base URL and network/DNS instructions.
3. Sandbox credentials provisioned for this application, tenant binding,
   authentication method, scopes/permissions, and read/write authorization.
4. Written confirmation whether each proposed check is free or billable and
   whether synthetic writes and webhook registration are permitted.
5. Official schemas and pagination for shipments, NDRs, timeline, pincode
   serviceability, and all action requests/responses.
6. Webhook authentication/signature algorithm, signed bytes and headers,
   timestamp/replay handling, event schema, identifiers, retries, and delivery
   guarantees.
7. Published rate limits, timeout guidance, error codes/retry rules, and
   idempotency semantics for each operation.
8. Public HTTPS callback approval if an official webhook test is required.

## Verification boundary

Mock results do not establish official compatibility. No official response
shape, provider authentication, action result, rate limit, or webhook behavior
is marked verified. Implement or modify the production adapter only after the
authoritative contract and authorization above are received. Keep mock mode
for local and acceptance-test use. Do not enable TMS writes against an
unverified host.

Existing detailed mock/official distinction and historical evidence are in
[`docs/OFFICIAL_TMS_VERIFICATION.md`](docs/OFFICIAL_TMS_VERIFICATION.md).
