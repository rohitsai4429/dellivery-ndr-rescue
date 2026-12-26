# Final smoke test

Run after deployment approval against an isolated test tenant and approved
environment. Do not use real customer shipment data for synthetic scenarios.

## Before the run

- Record commit ID, backend URL, frontend URL, database migration revision,
  deployment ID, and UTC start time.
- Confirm backups and recovery contact; use a test tenant and test customer.
- Confirm official TMS is either verified and explicitly selected, or clearly
  disabled with mock mode labelled in the UI and logs.

## Checks

1. `GET /health` returns 200. `GET /ready` returns 200 only when PostgreSQL is
   reachable. Confirm startup logs contain no secret values.
2. From the frontend origin, sign in as an authorized operator. Confirm the
   session cookie is HttpOnly, Secure, SameSite=Lax, and requests include it.
3. If Brevo Free API access and a verified sender are configured, register a
   synthetic customer, receive the OTP, verify it, then keep the
   administrator customer/chat view open. Confirm the customer appears without
   a manual refresh within the polling interval.
4. Exchange messages in both directions. Confirm both sides update quickly,
   reload the page, and verify message persistence.
5. Assign five synthetic shipments to the customer. Confirm all five appear in
   that customer's portal and no other customer can retrieve them.
6. Sign in to a second tenant. Confirm its customer list and direct customer
   endpoints cannot read the first tenant's customer, messages, or shipments.
7. Restart the application. Confirm the customer, assignments, and messages
   persist and remain isolated.
8. Verify the frontend API requests are routed through Cloudflare Pages
   Functions to the intended backend, cookies survive the proxy, CORS permits
   only the configured origin, and invalid
   credentials are rejected.
9. Verify expected rate limits, error responses, and provider/database outage
   behavior. Confirm no OTP, password, API key, cookie, or shipment PII is
   emitted in logs.
10. Record actual HTTP status/body evidence with credentials and PII redacted,
    SQL count evidence, migration revision, and the test operator/date.

## Result record

Do not mark the release complete until each item has a recorded pass/fail,
evidence location, and owner for failures. This checklist has not yet been run
against hosted infrastructure.
