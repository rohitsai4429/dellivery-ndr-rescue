# Production Security Audit

**Assessment: NOT READY for production.** This is a source/configuration
review; it is not a penetration test or hosted security certification.

## Reviewed controls

| Area | Current evidence | Status / remaining action |
|---|---|---|
| Customer passwords | Salted PBKDF2-HMAC-SHA256, 310,000 iterations; legacy SHA-256 hashes are upgraded after successful authentication. | Local implementation and unit tests exist. Review historical-hash exposure and password policy with the owner. |
| Google OAuth | Google ID token verification checks audience, issuer, subject, verified email, and then requires the app's email OTP flow. | Client ID and production OAuth redirect/origin configuration are not verified. |
| Email OTP | Six digits, HMAC digest, five-minute expiry, five verification attempts, resend interval and per-customer hourly send cap; explicit SMTP or Brevo HTTPS provider. | Brevo Free access, verified sender and delivery are not verified. Provider failures do not fall back or bypass OTP. No IP-wide registration/OTP-send abuse control is evident. |
| Sessions | HMAC-signed, 12-hour default expiry, separate operator/customer role claims. Cookies are HttpOnly and SameSite=Lax; Render config sets Secure. | Signing-key rotation/revocation behavior and actual hosted cookie delivery are unverified. Cookie tokens have no server-side revocation store. |
| CSRF/CORS | Exact configured CORS origins; credentialed CORS; browser uses the same-origin Vercel Edge proxy for the selected deployment. | No synchronizer/double-submit CSRF token. SameSite=Lax and same-origin proxy reduce cross-site cookie risk; final domains and proxy behavior must be verified. |
| Tenant/ownership | Operations queries filter by tenant. Customer routes filter by customer and tenant. Cross-tenant/resource lookups generally fail closed. | No independent tenant adversarial test against hosted Neon/TMS exists. |
| Admin/manager RBAC | Operations authentication maps an operations key/session to a tenant. | No separate operator identity or manager/admin permission model was found. One tenant credential grants the operations surface. Confirm this matches the access-control requirement before production. |
| Shared login limiting | PostgreSQL sliding-window state and transaction advisory locking; 10 failed attempts per 60 seconds; hashed keys; 429 plus Retry-After. | Two-process test exists. Production source-IP forwarding is unverified; Uvicorn/Docker command does not explicitly configure a trusted Render proxy chain. Do not blindly trust client-supplied `X-Forwarded-For`. |
| Input/injection | Pydantic request models; SQLAlchemy expressions; limiter raw SQL uses bound parameters. Frontend renders messages as text. | Continue API-level fuzzing and size limits in acceptance/security testing. No direct SQL string interpolation path was found in the reviewed limiter. |
| Secrets/rotation | Secrets are environment-based; no secret is needed in Vite variables. Fernet keyring supports decrypting old keys and encrypting with the newest key. | Verify dashboard access, key backup/rotation ceremony, and alerting. Rotating session secret invalidates existing sessions. |
| Sensitive data | Conversation state/action data and TMS credentials use Fernet at application level. Logs reviewed for provider errors use error labels/types, not prompts. | No documented retention/deletion schedule, privacy request procedure, or restore-time key custody evidence. Database/backup encryption settings are provider-plan dependent and unverified. |
| Audit/incident response | App has health/error summaries and operational events. | No verified centralized tamper-resistant security audit sink, alert routing, incident owner, or response runbook. |

## Findings to close

1. **High — official TMS has not been live-verified.** The Render configuration
   selects the Dellivery provider and rejects mock mode in production, but the
   owner-confirmed base URL, credentials, response schemas, and sandbox
   behavior remain unverified. Do not route production customer actions until
   these gates pass.
2. **High — deployment and recovery controls are not verified against hosted
   services.** Neon PITR/retention, Render environment, Vercel domains, and
   production cookie/CORS checks need owner-approved access.
3. **Medium — tenant-level shared operations credential has no per-person
   RBAC/audit attribution.** Confirm the business requirement or add an
   approved operator identity/RBAC design before inviting multiple staff.
4. **Medium — trusted proxy/client IP handling for rate-limit keys is not
   verified.** Establish the platform proxy chain and test spoof resistance.
5. **Medium — OTP sending/registration abuse limits are customer-scoped but
   no global/IP quota was verified.** Review expected abuse and email costs;
   add controls if required before opening registration publicly.
6. **Medium — data retention and security incident procedures are not
   defined.** Set approved retention, access review, breach escalation, and
   key custody policy.

## Regression checks

Password hashing, OTP single-use/expiry, tenant ownership, session validation,
credential encryption, customer/admin routes, and login rate limiting have
local tests in `backend/tests/`. Run the deterministic backend suite and the
PostgreSQL integration suite against an isolated database before release.
There is no hosted penetration test evidence.
