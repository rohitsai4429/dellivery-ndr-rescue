# Dellivery NDR Rescue AI — Architecture

## 1. High-Level System Architecture

```mermaid
flowchart LR
    Customer["Customer (WhatsApp-style Web UI)"] -->|Isolated Demo API| API["FastAPI Backend (:8000)"]
    Operator["Operations Team (React Console :5173)"] -->|HttpOnly Session Cookie / X-Operations-Key| API
    Eval["Competition Eval Harness"] -->|POST /api/eval/* (Feature-flagged)| API

    API --> Graph["Compiled LangGraph Workflow"]
    Graph --> Safety["PII Masking & STOP Engine"]
    Graph --> Rules["Multilingual NLU & Business Rules"]
    Graph --> Gemini["Gemini 3.5 Flash Lite (Optional Assist / Fallback)"]

    API --> Executor["Idempotent Action Executor"]
    Executor --> DB[("PostgreSQL 16: local or Neon (Encrypted JSON & Credentials)")]
    Executor --> RateLim["Per-Key Token/Window Rate Limiter (30/min)"]
    RateLim --> TMS["TMS Client (Retry + Backoff + Jitter)"]
    TMS --> MockTMS["Local Mock TMS (:8001, local seed data)"]
    TMS -.->|Dellivery adapter implemented; live verification pending| OfficialTMS["Official TMS Sandbox"]
    OfficialTMS -.->|Webhook callback URL capability| Webhook["Webhook Receiver"]
    Webhook --> DB

    API --> Scheduler["Persistent Reminder Scheduler (SKIP LOCKED)"]
    API --> Voice["Simulated Voice Escalation Adapter (Bonus)"]
    Scheduler --> DB
```

The mock image is synthetic-only; local seed data is not included in the image
or committed to Git. Earlier cloud-persistence checks are historical and do not
verify the database or hosted services used by a future release. See
`RELEASE_READINESS.md` for the current local database and deployment audit.
Public application services have not been deployed by this release audit.

## 2. Hybrid AI & LangGraph Conversation Flow

```mermaid
stateDiagram-v2
    [*] --> safety_check
    safety_check --> opt_out_reply: STOP / Opt-out detected
    safety_check --> process_turn: Safe message
    opt_out_reply --> finalize_reply
    process_turn --> validate_policy: Deterministic rules + optional Gemini assist
    validate_policy --> finalize_reply: Re-validate confirmation & payload
    finalize_reply --> [*]
```

Why hybrid AI instead of an unrestricted tool-calling LLM?
- **Safety:** The LLM never holds TMS credentials and never directly executes shipment mutations.
- **Reliability:** When Gemini returns transient HTTP 503 or timeouts, the deterministic fast path handles supported intents cleanly with ~30 ms p50 latency.
- **Authorization:** Every state transition (`reschedule`, `update_address`, `confirm_rto`, `switch_prepaid`, `opt_out`) requires exact normalized confirmation AND passes `BusinessValidator` + brand policy + serviceability check immediately before write-back.

## 3. Database Entity-Relationship Diagram

```mermaid
erDiagram
    BRANDS ||--o{ SHIPMENTS : owns
    SHIPMENTS ||--o{ CONVERSATIONS : has
    SHIPMENTS ||--o{ TMS_ACTIONS : tracks
    SHIPMENTS ||--o{ TIMELINE_EVENTS : logs
    SHIPMENTS ||--o{ VOICE_CALLS : escalates
    CONVERSATIONS ||--o{ MESSAGES : contains
    CONVERSATIONS ||--o{ REMINDERS : schedules
    CONVERSATIONS ||--o{ TMS_ACTIONS : initiates
    CONVERSATIONS ||--o{ VOICE_CALLS : triggers
    TENANT ||--o{ TMS_WEBHOOK_REGISTRATIONS : registers
    TMS_WEBHOOK_REGISTRATIONS ||--o{ TMS_WEBHOOK_EVENTS : receives

    BRANDS {
        string id PK
        string tenant_id
        string name
        string tone
        json allowed_actions
        json supported_languages
        int reminder_interval_minutes
        json messaging_preferences
    }
    SHIPMENTS {
        string id PK
        string tenant_id
        string awb
        string brand_id FK
        string ndr_reason
        string status
        string preferred_language
        bool opted_out
    }
    CONVERSATIONS {
        string id PK
        string shipment_id FK
        string language
        string status
        json_encrypted state
        text encrypted_tms_credential
        bool human_takeover
        int reminder_count
        datetime reminder_due_at
    }
    TMS_ACTIONS {
        string id PK
        string conversation_id FK
        string shipment_id FK
        string action_type
        string idempotency_key UK
        json_encrypted payload
        json_encrypted response
        string status
        int retry_count
    }
    TMS_WEBHOOK_REGISTRATIONS {
        string id PK
        string tenant_id
        string token_hash UK
        text encrypted_token
        string status
    }
    TMS_WEBHOOK_EVENTS {
        string id PK
        string webhook_id FK
        string tenant_id
        string event_hash UK
        json_encrypted payload
        string processing_status
    }
```

## 4. Reliable TMS Write-Back & Reconciliation Sequence

```mermaid
sequenceDiagram
    participant C as Customer
    participant S as ConversationService
    participant A as ActionExecutor
    participant DB as PostgreSQL
    participant T as TMS API

    C->>S: "Yes" (exact confirmation)
    S->>DB: Verify state, brand rules, opt-out, lock row
    S->>A: execute(conv_id, action, payload, api_key)
    A->>DB: INSERT tms_actions (status=pending, sha256 idempotency_key)
    A->>DB: UPDATE status=executing (atomic claim)
    A->>T: POST documented provider action + Bearer + Idempotency-Key
    alt 2xx accepted
        T-->>A: HTTP success
        A->>T: GET /v1/shipments/{awb}
        T-->>A: Provider status and timeline
        A->>DB: status=completed, refresh status when present, append local timeline
    else 504 / Timeout (lost response)
        T--xA: Response lost
        A->>DB: status=uncertain (DO NOT auto-replay)
        Note over A,T: Operator triggers reconcile_uncertain()
        A->>T: GET /v1/shipments/{awb}
        T-->>A: Remote state and timeline
        A->>DB: Complete only when the expected state is explicitly reflected
    end
```

Webhook callbacks use a tenant-specific random capability in the callback URL;
the provider is not required to send an undocumented signature/header. Payloads
are size-limited, encrypted, and exact-payload deduplicated. Valid `ndr.created`
events are processed by retrieving and associating the shipment with the
registering tenant; transient lookup failures remain retryable. Other event
types remain `awaiting_contract_validation` until their contract is confirmed.

## 5. Security, Tenant Isolation & Encryption

- **Tenant identity:** HMAC-SHA256 fingerprint using stable `TENANT_FINGERPRINT_KEY`.
- **Operations auth:** Unique strong keys per tenant (`OPERATIONS_TENANT_KEYS`) via `X-Operations-Key` or signed `HttpOnly`, `SameSite=Lax` session cookie (`/api/auth/login`).
- **Encryption at rest:** `fernet:v1:` envelope encryption via `EncryptedJSON` TypeDecorator for `conversations.state`, `tms_actions.payload`, `tms_actions.response`, plus `conversations.encrypted_tms_credential`. Supports ordered multi-key keyring rotation without losing tenant identity.
- **PII masking:** Regex + known-value masking before any LLM call, message storage, or log write.
- **Idempotency & concurrency:** SHA-256 canonical idempotency keys + partial unique index `uq_tms_actions_active_shipment` on `status IN ('pending', 'executing', 'uncertain')`.
- **Evaluation isolation:** `/api/eval/*` is disabled by default (`ENABLE_EVAL_ENDPOINTS=false`), rejects blank keys, and never falls back to global credentials.

## 6. Design Trade-offs

| Decision | Benefit | Trade-off |
|---|---|---|
| FastAPI + async SQLAlchemy | High I/O concurrency, strict Pydantic validation | Requires careful async transaction scoping |
| Hybrid LangGraph + Gemini | Deterministic safety & ~30 ms fast path; LLM fallback | Needs maintenance of multilingual patterns |
| Postgres-backed reminder queue | Zero Redis/Celery operational overhead | Polling latency (~5s default) |
| Cookie session auth for Console | Operations key never exposed in JS bundle | Needs `SESSION_COOKIE_SECURE=true` in HTTPS prod |
| Strict TMS provider selection | Mock remains isolated from official-mode failures | Live response schemas remain blocked while sandbox DNS is unavailable |
| Webhook payload quarantine | Unknown envelopes are encrypted and queued without side effects | NDR business ingestion waits for event-schema verification |
