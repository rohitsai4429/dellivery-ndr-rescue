# AI Walkthrough Notes & Interview Preparation

## 1. Code Walkthrough by Module
- **`backend/app/main.py`**: FastAPI entry point, CORS, `/health`, `/ready`, HttpOnly cookie auth (`/api/auth/*`), exact competition eval routes (`/api/eval/*`), isolated public demo routes (`/api/demo/*`), and tenant-scoped operations APIs (`/api/operations/*`).
- **`backend/app/agents/graph.py`**: Compiled LangGraph `StateGraph` (`safety_check → opt_out_reply | process_turn → validate_policy → finalize_reply`).
- **`backend/app/agents/nodes.py` & `validators.py`**: Multilingual rule engine (EN/Hinglish/HI/TA), relative dates in `Asia/Kolkata`, exact confirmation parsing, and deterministic validation (0–3 days, no Sundays, valid slots, Indian pincode format).
- **`backend/app/agents/llm.py` & `prompts.py`**: Gemini 3.5 Flash Lite structured intent extraction (`IntentResult`) — decoupled from authorization and tool execution.
- **`backend/app/agents/safety.py`**: PII masking (regex + known shipment values) and multi-language STOP detection.
- **`backend/app/integrations/tms_client.py` & `rate_limiter.py`**: Async HTTPX client, sliding-window 30/min per-key limiter, bounded exponential backoff with jitter, `Retry-After` support, `check_pincode()`.
- **`backend/app/services/action_executor.py`**: Pre-persisted `pending` intent, atomic `executing` claim, canonical SHA-256 `Idempotency-Key`, partial unique DB index, uncertain write handling (never auto-replays!), and read-only reconciliation.
- **`backend/app/services/conversation_service.py`**: Persistent orchestration, brand enforcement, pincode serviceability gate, dynamic Gemini assist with fallback, reminder scheduler (`SKIP LOCKED`), and stale-work recovery.
- **`backend/app/core/credentials.py` & `session.py`**: Fernet `fernet:v1:` envelope encryption (`EncryptedJSON`), ordered multi-key rotation, stable HMAC-SHA256 tenant fingerprints, and HMAC-signed session cookies.
- **`backend/app/services/voice_adapter.py`**: Bonus simulated outbound voice call adapter gated by opt-out and reminder count.
- **`frontend/src/pages/*`**: 8 enterprise React screens backed by TanStack Query, Recharts, Zod, and Tailwind CSS.

## 2. Three Mandatory Competition Interview Scenarios

### Scenario 1: A wrong delivery reschedule happened. Explain to the Dellivery Ops Head — containment, root cause, prevention.
- **Immediate Containment:** Pause automation on the affected shipment/tenant (`takeover`), inspect `timeline_events` and `tms_actions` (encrypted payload + response), manually notify the courier/customer to hold or correct the run, and record the operator intervention.
- **Root Cause Analysis:** Check whether the issue came from (a) ambiguous customer phrasing/relative date timezone mismatch, (b) stale confirmation reused after the customer changed their mind, (c) concurrent duplicate submission, or (d) an un-reconciled `504` timeout. Our audit trail logs `CUSTOMER_MESSAGE`, `CUSTOMER_CONFIRMED`, `TMS_ACTION_PREPARED`, and `TMS_ACTION_COMPLETED` with PII-safe metadata.
- **Prevention:** Exact normalized confirmation (negatives always win), invalidating confirmation on every new date/slot edit, `Asia/Kolkata` timezone pinning, `BusinessValidator` re-check immediately before execution, partial unique DB index, and adding a regression test for the exact phrasing.

### Scenario 2: Project scoping decisions and technical trade-offs.
- Prioritized **mandatory reliability & safety** (idempotency, tenant isolation, encryption, STOP, 8-screen console, eval harness) over premature infrastructure (no Kubernetes, microservices, Redis, or Celery).
- Chose **hybrid LangGraph + Gemini** rather than unrestricted tool-calling agents so LLM outages (like HTTP 503) degrade gracefully and zero hallucinations can execute TMS writes.
- Used **PostgreSQL `SKIP LOCKED`** for the 1-reminder scheduler — simple, durable across restarts, zero extra broker cost.
- Kept **official TMS cleanly separated** and honestly flagged `BLOCKED` while verifying every reliability flow on the isolated mock simulator.

### Scenario 3: Metrics to measure during the first week of a real pilot rollout.
- **Reach & Speed:** NDR contact rate (vs 35% manual baseline), median outreach latency (target <30 min), median resolution time (target <2 hrs).
- **Outcomes:** Re-attempt scheduled rate, **actual** second-attempt delivery success rate (target >70%), RTO conversion rate (target 31% → <24%), confirmed RTO vs customer-refused rate.
- **Reliability & Safety:** Duplicate write count (must be **0**), uncertain-action rate & reconciliation time, STOP compliance (**100%**), human escalation rate, LLM error/fallback rate.
- **Unit Economics:** Total cost per rescued shipment (LLM tokens + WhatsApp + voice + ops time; target **≤ ₹10**).

## 3. Forty Project-Specific Technical Q&As

1. **Why FastAPI?** Async I/O fits concurrent HTTP calls to Postgres, TMS, and Gemini; built-in Pydantic validation and OpenAPI docs enforce strict eval contracts.
2. **Why LangGraph?** Explicit stateful DAG (`StateGraph`) separates safety, NLU, validation, and response nodes with conditional routing and testability.
3. **Why not an unrestricted ReAct agent?** Unrestricted agents risk prompt injection, unauthorized refunds/discounts, and duplicate TMS writes.
4. **How does Gemini extract intent?** `ChatGoogleGenerativeAI(...).with_structured_output(IntentResult)` receives masked text + IST current date and outputs strict enum intent/language + fields.
5. **What happens if Gemini returns HTTP 503?** Exception is caught cleanly, `llm_health` records `degraded`, and deterministic multilingual handling proceeds without fabricating success.
6. **How is conversation state persisted?** JSON state in `conversations.state`, encrypted at rest via `EncryptedJSON` (`fernet:v1:`).
7. **How does confirmation work?** Only exact normalized affirmations confirm a pending action; explicit negatives (`no`, `nahi`, `नहीं`, `இல்லை`) always override.
8. **What if a customer says "Yes, tomorrow evening instead"?** Date/slot extraction runs **before** confirmation handling, updates the payload, and resets `confirmation_received=False`.
9. **How do retries work?** `TMSClient` retries 5xx, transport errors, and 429 up to `tms_max_retries` (default 3); never retries 4xx validation errors (400/404/422).
10. **How does exponential backoff work?** `delay = min(2 ** attempt, 30) + random.uniform(0, 0.5)`.
11. **Why add jitter?** Prevents thundering-herd retry spikes when a degraded TMS recovers.
12. **How does client-side rate limiting work?** Async per-`(base_url, sha256(api_key))` sliding 60-second deque enforcing max 30 requests/minute.
13. **How is `Retry-After` handled?** On HTTP 429, `delay = max(delay, float(Retry-After))`.
14. **How do idempotency keys prevent duplicates?** Canonical SHA-256 of `{shipment_id, action_type, payload}` persisted before sending `Idempotency-Key` header; reused across retries/restarts.
15. **What happens when a TMS write succeeds but the response is lost (`504`)?** `action_executor` transitions the row to `uncertain` and **does not auto-replay**.
16. **How are uncertain actions reconciled?** Operator triggers `reconcile_uncertain()`, which runs a read-only `GET /v1/shipments/{awb}` and only marks `completed` if remote state matches the requested payload.
17. **What prevents two simultaneous `"Yes"` messages from double-booking?** Row lock (`SELECT ... FOR UPDATE` on `conversations`), `processing_started_at` lease, atomic `UPDATE ... WHERE status='pending'`, and partial unique index `uq_tms_actions_active_shipment`.
18. **How do Postgres transactions avoid deadlocks?** Short transactions with no external HTTP calls inside DB locks; external TMS calls happen outside the locked session.
19. **How does tenant isolation work?** HMAC-SHA256 tenant fingerprint scopes every brand, shipment, conversation, action, timeline, and operations query; cross-tenant access returns `404`.
20. **Why use `TENANT_FINGERPRINT_KEY` separately from the encryption key?** So rotating Fernet encryption keys does not change tenant IDs stored in the database.
21. **How does keyring rotation work?** `EVALUATION_CREDENTIAL_ENCRYPTION_KEYS` lists `[new_key, old_key]`; index 0 encrypts new writes, all keys decrypt old rows until backfill finishes.
22. **How does PII masking work?** `SafetyEngine` masks known customer name/phone/address plus regex patterns (email, phone, card, pincode, AWB, UPI) before LLM calls or storage.
23. **How does STOP override everything?** Checked before human takeover and busy leases; marks `opted_out=True` locally, cancels queued reminders, and syncs opt-out to TMS.
24. **What if the TMS opt-out call fails?** Local opt-out remains enforced permanently so the customer is never messaged again.
25. **Why use `Asia/Kolkata` timezone?** Relative phrases like `"kal"`/`"tomorrow"` and Sunday delivery bans must match Indian customer local calendar dates, not UTC.
26. **How are Sundays restricted?** `BusinessValidator` and `mock_tms` reject `delivery_date.weekday() == 6`.
27. **How are pincodes checked?** Local regex `[1-9]\d{5}` plus provider `GET /v1/pincodes/{pin}` check before confirming address updates.
28. **How do reminders survive restarts?** Stored in Postgres (`conversations.reminder_due_at` + `reminders` table with unique `(conversation_id, reminder_number)` constraint).
29. **How do multiple workers avoid sending duplicate reminders?** `SELECT ... FOR UPDATE SKIP LOCKED` + unique `(conversation_id, reminder_number)`.
30. **What cancels a queued reminder?** Customer reply, resolution, STOP opt-out, or human takeover.
31. **What happens if the customer ignores the reminder?** After the second window expires, conversation status moves to `escalated` and `human_takeover=True`.
32. **How does human takeover prevent races with AI?** Locks conversation row, rejects takeover if an action is active/uncertain, pauses AI, and clears pending confirmations on resume.
33. **Why is human reply status `persisted_not_delivered`?** Honest labeling: no live outbound WhatsApp Business provider is connected in this environment.
34. **How does brand configuration (G2) work?** Tenant-scoped `brands` table stores `tone`, `supported_languages`, `allowed_actions`, and `reminder_interval_minutes`, re-read dynamically on every turn and action execution.
35. **How does the frontend authenticate without leaking API keys?** `POST /api/auth/login` verifies the key server-side and sets an `HttpOnly`, `SameSite=Lax` HMAC-signed cookie. No keys in `VITE_*`!
36. **How does the public `/chat` demo stay safe?** Uses an isolated `DEMO_TMS_API_KEY` solely server-side against mock TMS, separated from eval and admin operations.
37. **Why separate deterministic 300/300 from live Gemini eval?** Deterministic proves rules/state/safety coverage; live Gemini measures real model latency, error rate, and token cost.
38. **What general bugs did field-level eval catch?** Tamil `"மதியம்"` mapped to `"evening"`, Hinglish `"dopahar"` missing, and Hindi/Hinglish/Tamil postposition landmarks (`ke paas`, `के पास`, `அருகில்`). Fixing them raised field accuracy from 88.1% to 100.0%.
39. **How is cost per rescued shipment computed?** `(estimated LLM token cost + WhatsApp message cost + voice cost) / rescue actions` (₹3.71 deterministic, ₹3.94 live Gemini sample — well under ₹10).
40. **Why is the official TMS marked `BLOCKED`?** No owner-confirmed sandbox base URL or authorized credentials have been supplied for live verification; no hostname is hardcoded and the adapter never silently falls back to the mock.
41. **How are outbound voice calls implemented?** `SimulatedVoiceAdapter` checks opt-out and `reminder_count >= 1`, enforces unique `(conversation_id, call_number)` DB constraint, and logs clearly labeled `simulated: true` timeline events.
42. **What happens on backend restart mid-conversation?** `recover_stale_work()` marks stale `executing` actions as `uncertain` and clears expired `processing_started_at` leases while preserving encrypted state.
