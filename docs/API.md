# API

## Public
- `GET /health`

## Dellivery TMS provider adapter

The provider client selects exactly one configured provider:
`TMS_USE_MOCK=true` uses the local mock; `false` uses `TMS_BASE_URL`. Errors
from the selected provider are surfaced and never trigger a mock fallback.

Authenticated calls use `Authorization: Bearer <key>`. NDR requests use
`status=open|closed`, `page`, `per_page` (maximum 50), and optional `awb`.
Pagination follows `next_page` until it is `null`. Writes send the persisted
`TMSAction.idempotency_key` in `Idempotency-Key`; retries reuse the same key.

Internal business actions map to provider writes as follows:

| Internal action | Provider endpoint | Provider payload |
|---|---|---|
| `reschedule` | `POST /v1/shipments/{awb}/reattempt` | `date`, `slot`, `note` |
| `update_address` | `POST /v1/shipments/{awb}/address` | `line1`, `landmark`, `city`, `pincode` |
| `switch_prepaid` | `POST /v1/shipments/{awb}/payment-mode` | `{"mode":"prepaid"}` |
| `confirm_rto` | `POST /v1/shipments/{awb}/rto` | `reason` |
| `opt_out` | `POST /v1/shipments/{awb}/opt-out` | `{}` |

`GET /v1/shipments/{awb}` supplies shipment state and timeline; the adapter
requires a string `status` and a timeline array when timeline data is requested.
`GET /v1/pincodes/{pincode}` must return a boolean `serviceable`. An unknown
response shape is reported as a provider contract error and blocks address
confirmation. No payment-link support is assumed.

The guarded [official sandbox verification runner](../scripts/verify_official_tms.py)
uses the local `TMS_API_KEY` without printing it and is restricted to the
official base URL. It is read-only by default; `--allow-writes` is required
for synthetic NDRs and test actions. See
[OFFICIAL_TMS_VERIFICATION.md](OFFICIAL_TMS_VERIFICATION.md) for run commands,
status meanings, and unverified response shapes.

## Evaluation endpoints
Enabled only with `ENABLE_EVAL_ENDPOINTS=true`.

- `POST /api/eval/conversations`
- `POST /api/eval/conversations/{id}/messages`

## Operations endpoints
Require `X-Operations-Key` matching one unique credential in
`OPERATIONS_TENANT_KEYS`. The matching tenant fingerprint scopes every
operations query and resource lookup; a tenant cannot access another tenant's
shipments, conversations, brands, or actions.

- `GET /api/operations/shipments`
- `GET /api/operations/conversations/{id}`
- `POST /api/operations/conversations/{id}/takeover`
- `POST /api/operations/conversations/{id}/reply`
- `POST /api/operations/conversations/{id}/resume`
- `GET /api/operations/escalations`
- `GET /api/operations/actions/uncertain`
- `POST /api/operations/actions/{id}/reconcile`
- `PUT /api/operations/brands/{id}`
- `GET /api/operations/shipments/{id}/timeline`
- `POST /api/operations/webhooks/register`
- `GET /api/operations/webhooks/events`
- `GET /api/operations/metrics`

Webhook registration uses the tenant's encrypted TMS credential and requires
`TMS_WEBHOOK_PUBLIC_BASE_URL` to be an HTTPS origin. It registers a callback
URL containing a high-entropy capability token; the token is encrypted at rest,
only its hash is used for lookup, and callback access logging is disabled in
the supplied Nginx/Docker configuration. No undocumented provider signature
or authentication header is assumed. Inbound JSON is size-limited, encrypted
at rest, tenant-scoped, and deduplicated by canonical payload hash. Since the
official event envelope has not been retrievable, received payloads remain in
`awaiting_contract_validation`; they are not yet converted into shipments or
used to trigger customer communications.

Human replies are persisted with PII masking and return
`persisted_not_delivered`; an outbound messaging provider is not configured.
Reminder jobs are durable queue records, not proof of delivery. Uncertain TMS
writes are only marked complete when a read-only shipment check reflects the
requested action. Otherwise they remain blocked for operator review; the
application does not automatically retry uncertain writes.

Evaluation endpoints are disabled by default and must not be exposed as
production customer-facing endpoints. Set `EVALUATION_CREDENTIAL_ENCRYPTION_KEY`
to a persistent Fernet key before enabling them. For rotation, configure
`EVALUATION_CREDENTIAL_ENCRYPTION_KEYS` as a JSON list with the active key
first and previous keys afterward. Set `TENANT_FINGERPRINT_KEY` to the current
fingerprint key before changing the active encryption key; keep it stable so
existing tenant IDs remain valid. The sensitive-state migration re-encrypts
persisted credentials, conversation state, and action payloads/responses using
the active key. Do not remove old keys until the migration completes successfully.
Downgrading that migration restores structured JSON to plaintext for
compatibility, so production downgrades require an explicit data-handling plan.

The mandatory evaluation endpoint request and response shapes are unchanged:
`POST /api/eval/conversations` accepts `{ "awb", "tms_api_key" }` and returns
`{ "conversation_id", "messages": [{ "text" }] }`; the messages endpoint
accepts `{ "text" }` and returns `{ "messages": [{ "text" }] }`.
