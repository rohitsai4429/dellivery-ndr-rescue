# Demo Script & Walkthrough Outline

## Five-Minute Project Demo Script

### Minute 0:00 – 0:45 | Problem & Solution Overview
- Open `/` (Operations Overview) after signing in with the tenant operations key.
- Explain the business problem: 18% COD first-attempt failure rate, ₹150–₹200 RTO cost per shipment, Gurugram desk reaching only ~35%.
- Show KPI cards, NDR reason distribution, projected RTO range (explicitly labeled **Projected Estimate**), and provider health strip honestly showing **Official TMS: BLOCKED (Local Mock Active)**.

### Minute 0:45 – 2:15 | Live Multilingual WhatsApp-Style Customer Chat
- Navigate to `/chat` (isolated demo mode — no admin key exposed to browser).
- Demo 1 (English): Select a synthetic shipment → send `"Tomorrow morning"` → show agent asks exact confirmation → send `"Yes"` → show resolved status and local mock write-back. Do not describe this as an official-provider action.
- Demo 2 (Hinglish + Serviceability): Send `"Address galat hai House 12 MG Road, Apollo Hospital ke paas, 999999"` → show pincode `999999` rejected → send `"560001"` → confirm `"Haan sahi hai"` → resolved!
- Demo 3 (Tamil Prepaid): Send `"ஆன்லைனில் பணம் செலுத்த வேண்டும் UPI"` → `"ஆம் சரி"` → show mock payment-mode conversion. No payment link is promised or generated.
- Demo 4 (STOP): Send `"STOP"` → show immediate opt-out suppression.

### Minute 2:15 – 3:15 | Operations Console, Human Takeover & Timeline
- Open `/conversations` → show live persisted transcripts, AI state bar, Human Takeover → send operator reply (labeled `persisted_not_delivered`) → Resume AI (clears pending confirmations).
- Open `/timeline` → show chronological PII-safe persisted events & demonstrate Bonus Pincode Serviceability lookup (`560001` vs `999999`).

### Minute 3:15 – 4:15 | Evaluation Harness (G1) & Brand Settings (G2)
- Open `/evaluations` → show the latest deterministic result (**300/300 outcomes, 370/370 fields, 70/70 safety; p50 36.661 ms; ₹3.71/rescue**) and bounded live Gemini result (**20/20 outcomes; 3 transient errors caught by fallback; ₹0.0454 estimated model-token cost**). The 20-case sample contains English, Hinglish, and Hindi, not Tamil; see `docs/EVALUATION_REPORT.md`.
- Open `/brands` → edit tone, languages, allowed actions, and reminder interval; explain how policies are tenant-scoped and enforced before every TMS write.

### Minute 4:15 – 5:00 | System Health, Security & Reliability
- Open `/health` → highlight PostgreSQL connectivity, encryption keyring status, reminder scheduler heartbeat, uncertain action reconciliation queue, and honest mock-vs-official labeling.

## Twenty-Minute Technical Walkthrough Outline
1. **0–3 min:** Discovery, scoping, trade-offs, and pilot metrics (`docs/discovery.md`).
2. **3–7 min:** Backend architecture — FastAPI, async SQLAlchemy, Alembic migrations, compiled LangGraph hybrid orchestration (`backend/app/agents/graph.py`, `nodes.py`, `llm.py`).
3. **7–11 min:** Reliable TMS integration — rate limiting (30/min/key), retries/backoff/jitter, `Idempotency-Key`, lost-response simulation, and uncertain-action reconciliation (`tms_client.py`, `action_executor.py`).
4. **11–14 min:** Safety, privacy, and multi-tenancy — PII masking, STOP priority, Fernet keyring encryption, stable tenant fingerprints, HttpOnly session cookie auth (`safety.py`, `credentials.py`, `session.py`).
5. **14–17 min:** Reminders, human takeover, brand policy, and bonus features (pincode serviceability & simulated voice adapter).
6. **17–20 min:** Evaluation harness (G1), cost model, testing pyramid, CI/CD, deployment readiness, and honest remaining blockers.
