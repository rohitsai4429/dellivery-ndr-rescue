# Official Dellivery TMS Verification

**Status: NOT LIVE-VERIFIED.** The adapter is implemented against the
contract supplied for this project and exercised with mocked HTTP tests. No
official request, tenant provisioning, webhook registration, deployment, or
live write has been performed. The sandbox hostname has not been supplied and
is deliberately not embedded in code or documentation.

## Contract coverage

The adapter supports Bearer authentication, NDR pagination, shipment and
pincode reads, all specified shipment actions, sandbox NDR and tenant
provisioning, and webhook registration. Writes include an `Idempotency-Key`.
The client handles 429 `Retry-After`, bounded retries for transient 5xx
responses, timeouts, and sanitized errors. Reattempt date/slot validation is
performed in `Asia/Kolkata` before a write.

HTTP-stub and local tests cover request construction, pagination, action
payloads, idempotency, retry behavior, validation, credential encryption and
tenant isolation, and webhook deduplication/retry. They do not establish live
connectivity, official response shapes, provider credential validity, or
official service behavior.

The application explicitly provisions one sandbox tenant per authenticated
operations tenant/name and encrypts its credential at rest. The credential is
not returned to the frontend. Valid `ndr.created` callbacks are token
authenticated, validated, deduplicated, persisted, tenant-associated, and
processed by looking up the shipment. Provider lookup failures are retryable
on duplicate delivery. Other event types remain stored for contract review.
No provider webhook signature format is invented.

## Owner inputs and confirmation still required

1. Owner-confirmed HTTPS sandbox URL for `DELLIVERY_TMS_BASE_URL`.
2. Authorized provisioning credential for
   `DELLIVERY_TMS_PROVISIONING_API_KEY`, and a separate authorized tenant
   credential for a read-only smoke test (`TMS_API_KEY`).
3. Confirmation of the provisioning response field for the issued tenant key
   and any provider tenant identifier.
4. Confirmation of official NDR, shipment, pincode, and action response
   envelopes used by the adapter.
5. Confirmation of the `ndr.created` event envelope, webhook delivery and
   retry guarantees, and permission to register the deployed callback URL.
6. Confirmation of idempotency semantics and explicit authorization before
   any synthetic write or tenant creation.
7. A safe one-off database migration procedure before any deployment.

## Guarded sandbox verification

The runner is [verify_official_tms.py](../scripts/verify_official_tms.py). It
requires `DELLIVERY_TMS_BASE_URL` to be configured with the owner-confirmed
HTTPS URL and `TMS_API_KEY` to contain an authorized sandbox tenant key. It
does not contain a default hostname, print credentials, or fall back to the
mock provider.

From `backend/`, after the owner supplies configuration and authorizes a
read-only check:

```powershell
uv run --locked python ../scripts/verify_official_tms.py
```

Writes require explicit authorization and `--allow-writes`. Creating a
provider tenant additionally requires `DELLIVERY_TMS_PROVISIONING_API_KEY`:

```powershell
uv run --locked python ../scripts/verify_official_tms.py --allow-writes --new-run
uv run --locked python ../scripts/verify_official_tms.py --allow-writes --create-tenant
```

Only synthetic data is used by write checks. `--new-run` creates new
idempotency keys. The runner emits response field names/types, not response
values or secrets. Do not pass `--webhook-url` unless the public HTTPS
callback is deployed and registration is explicitly approved. These commands
have **not** been run against the official service.

## Deployment gate

Do not enable production traffic or deploy until the owner-confirmed URL and
credentials are configured securely, response and webhook assumptions are
confirmed, the authorized sandbox smoke test succeeds, and the serialized
database migration process is ready. A passing mocked test is not evidence of
a live integration. See [OFFICIAL_TMS_INTEGRATION_STATUS.md](../OFFICIAL_TMS_INTEGRATION_STATUS.md)
and [PRODUCTION_DEPLOYMENT_GUIDE.md](../PRODUCTION_DEPLOYMENT_GUIDE.md).
