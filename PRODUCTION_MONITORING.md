# Production Monitoring and Incident Signals

## Existing signals

- `/health`: process health.
- `/ready`: PostgreSQL connectivity and TMS mode.
- Authenticated operations system health: scheduler state, pending/uncertain
  action counts, application error summaries, encryption configuration count,
  and LLM provider state/counters.
- The application logs sanitized provider error labels and avoids logging
  prompt content in the reviewed LLM call path. Uvicorn access logging is
  disabled in the Docker command.

These are application endpoints, not a complete monitoring setup. No verified
central log sink, metrics store, alert route, on-call owner, or retention
configuration was found. LLM health counters and estimated costs are
process-local and reset on restart; they do not replace provider billing
alerts or cross-replica telemetry.

## Signals to configure before production

- Instance health/readiness failures and restart/deploy events.
- Database connection failures, pool wait/timeout, saturation, migration
  failures, and backup/PITR status.
- Login/OTP 429 rates and unusual auth failures without recording raw IP,
  email, OTP, tokens, or message content in metric labels.
- TMS error rate/latency, webhook signature failures, duplicate/quarantined
  events, uncertain writes, and rate-limit responses after official contract
  verification.
- LLM provider 429/5xx/timeouts, deterministic fallback rate, circuit state,
  token usage and spend through provider consoles; enforce a budget alert
  there because app estimates are not hard spend controls.
- Scheduler/reminder failures, human escalation backlog, and customer/admin
  message delivery failures.

## Logging and response

Use structured, access-controlled logs with request/correlation ID and service
version. Redact credentials and customer PII. Define retention and access
review. Alert an assigned owner for sustained readiness failures, elevated
auth abuse, backup failure, uncertain TMS actions, or provider fallback
spikes. A security incident response owner, escalation channel, evidence
preservation process, and customer-notification process still need business
approval and documentation.
