# Dellivery NDR Rescue AI

Multilingual, reliable, privacy-safe AI platform to rescue failed cash-on-delivery (COD) shipments via WhatsApp-style conversations and write confirmed outcomes back to a Transport Management System (TMS).

Built for **India AI Open 2026 — Round 2 (FDE Build)**.

## Business Problem
- Dellivery serves ~2,000 D2C brands.
- ~18% of COD orders fail on the first delivery attempt (NDR).
- Each Return-to-Origin (RTO) costs **₹150–₹200** in two-way freight.
- The manual 40-person Gurugram NDR desk reaches ~35% of customers, often too late.

## Key Features
- **Compiled LangGraph Hybrid AI Agent** (`backend/app/agents/graph.py`): Deterministic safety & business rules combined with Gemini 3.5 Flash Lite structured intent extraction and graceful fallback.
- **Multilingual Native-Script Support**: English, Hinglish, Hindi (`हिंदी`), and Tamil (`தமிழ்`) across all 5 NDR reasons.
- **Resilient TMS Integration**: Official Bearer auth, `next_page`/`per_page` pagination, provider-action translation, 30 req/min per-key rate limiting, bounded 429/5xx retries, persistent SHA-256 `Idempotency-Key`, and read-only reconciliation for uncertain writes. Official response schemas still require live verification.
- **Per-Tenant Local Mock TMS**: Implements the supplied endpoint and request contract, loads a local 2,000-record seed when available (mock-generated fallback otherwise), injects deterministic failures (`X-Mock-Failure: 500|504|429|lost_response`), simulates pincode serviceability and labels prepaid links as simulated.
- **Webhook Reception**: Tenant-specific callback URLs, encrypted token and event storage, exact-payload duplicate suppression, and a review queue. Event processing into shipments is held until the official event envelope can be verified.
- **Enterprise 8-Screen React Console**:
  1. Operations Overview (`/`)
  2. NDR Shipment Management (`/shipments`)
  3. Isolated WhatsApp-Style Customer Chat Demo (`/chat` — no admin key required)
  4. Conversation Operations Console (`/conversations`)
  5. Interactive Shipment Timeline & Pincode Verifier (`/timeline`)
  6. Evaluation & Analytics Dashboard (`/evaluations`)
  7. Brand Settings (`/brands` — G2)
  8. System Health & Uncertain Action Queue (`/health`)
- **Security & Privacy**: PII masking before LLM/storage, immediate STOP opt-out priority, Fernet encryption at rest with multi-key rotation, stable HMAC-SHA256 tenant fingerprints, and `HttpOnly` session cookie auth.
- **Persistent Reminder Scheduler**: Exactly 1 reminder per conversation using Postgres `SKIP LOCKED`, cancellation on reply/resolution/STOP, and escalation on expiry.
- **Bonus Features**: Pincode serviceability check and simulated outbound voice call escalation adapter (clearly labeled `simulated: true`).

## Technology Stack
- **Backend:** Python 3.12, FastAPI, LangGraph, LangChain, Gemini 3.5 Flash Lite, PostgreSQL 16, SQLAlchemy Async, Asyncpg, Alembic, HTTPX, Pydantic, uv, Pytest, Respx, Ruff.
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, Recharts, Lucide React, Zod, Vitest.
- **Infrastructure:** Docker, Docker Compose, Nginx, GitHub Actions CI.

## Quick Local Startup

### 1. Start PostgreSQL 16
```powershell
docker start dellivery-db
# Or bring up the entire stack via Docker Compose:
docker compose up --build
```

### 2. Apply Migrations
```powershell
cd backend
$env:UV_LINK_MODE = "copy"
uv run alembic upgrade head
```

### 3. Start Local Mock TMS (`:8001`)
```powershell
$env:PYTHONPATH = "."
$env:MOCK_FAILURE_RATE = "0.0"
$env:MOCK_LOST_RESPONSE_RATE = "0.0"
backend\.venv\Scripts\uvicorn.exe mock_tms.main:app --host 127.0.0.1 --port 8001
```

### 4. Start FastAPI Backend (`:8000`)
```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

### 5. Start React Frontend (`:5173`)
```powershell
cd frontend
npm install
npm run dev
```

Open:
- Portal landing page: `http://127.0.0.1:5173/`
- Administrator login: `http://127.0.0.1:5173/admin/login`
- Customer login: `http://localhost:5173/customer/login`
- Administrator dashboard: `http://127.0.0.1:5173/admin/dashboard`

For the local synthetic fixture only, run `cd backend; $env:PYTHONPATH='.'; .\.venv\Scripts\python.exe scripts\seed_demo.py`.
Customer 1 is `customer01@synthetic.local` / `DemoPass01!`; Customer 2 is
`customer02@synthetic.local` / `DemoPass02!`. Synthetic customer fixtures are
intended only for local testing, not production authentication.
The former public `/chat` simulator API returns 404 when its demo credential
shares a tenant with Operations or when the official TMS provider is selected.
Customer shipment/chat access should use the authenticated customer portal.

## Customer Authentication Setup

Customer registration and password login send a six-digit email code. Codes
expire after five minutes, allow five guesses, and allow at most one resend per
minute and five sends in an hour. Google sign-in uses Google Identity Services
in the browser and verifies the ID token on the backend. Linking Google to an
existing email requires an explicit confirmation and an emailed code. Customer
sessions remain signed `HttpOnly` cookies and shipment reads remain scoped to
the customer ID stored in that session.

Apply the customer auth schema before starting the backend:

```powershell
cd backend
uv run alembic upgrade head
```

Configure `GOOGLE_CLIENT_ID` and `OTP_HMAC_SECRET` in the backend `.env`. Set
the same Google OAuth client ID as `VITE_GOOGLE_CLIENT_ID` in
`frontend/.env.local`. Add `http://localhost:5173` as an authorized JavaScript
origin in the Google Cloud OAuth client. This environment uses that local
origin.

For Gmail OTP delivery, enable 2-Step Verification on the sender’s Google
account, open **Google Account → Security → 2-Step Verification → App
passwords**, create an app password named `Dellivery`, and place the generated
16-character password in `SMTP_PASSWORD`. Configure `SMTP_USERNAME` and
`SMTP_FROM_EMAIL` with that Gmail address. The Gmail account must allow app
passwords; Google Workspace administrators can disable them. Keep these values
in `.env`, which is ignored by Git. Do not commit or print the app password.
Local SMTP delivery uses the default `OTP_EMAIL_PROVIDER=smtp`. The free
competition deployment uses the optional `OTP_EMAIL_PROVIDER=brevo` HTTPS
provider; see [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) for verified-sender
and secret configuration. Missing/rejected Brevo setup leaves OTP unavailable
and never bypasses authentication.

```dotenv
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-address@gmail.com
SMTP_PASSWORD=your-16-character-app-password
SMTP_FROM_EMAIL=your-address@gmail.com
SMTP_FROM_NAME=Dellivery NDR Rescue AI
SMTP_USE_TLS=true
```

Customer registration currently binds to the sole configured operations
tenant. When multiple operation tenants are configured, registration stays
disabled until a tenant-selection policy is configured, so customer shipment
ownership cannot be guessed.

## Running Tests & Evaluation
```powershell
# Backend deterministic tests + Ruff
cd backend
uv run pytest -q -m "not integration and not external"
uv run ruff check app ../mock_tms tests

# Backend live integration tests (requires DB + Mock TMS running)
uv run pytest -v -m integration

# Full 300-conversation deterministic G1 evaluation
uv run python ../evaluation/run_eval.py --mode deterministic

# Bounded live Gemini G1 evaluation
uv run python ../evaluation/run_eval.py --mode live --limit 20 --max-llm-calls 20

# Frontend typecheck, tests & production build
cd ../frontend
npm run typecheck
npm test
npm run build
```

## Current Feature Status & Known Limitations
- **Latest local checks (2026-12-26):** Backend Ruff passed and the deterministic backend suite reported **141 passed, 7 deselected**. Frontend `npm ci`, typecheck, lint, 5 unit tests, and production build passed. Build emitted two existing Zod/Rollup annotation warnings. These checks used mocked/local tests and do not verify external services.
- **Latest bounded live evaluation (historical):** 20/20 Gemini outcomes, 23/23 fields, and 5/5 safety checks; 3 transient calls were caught by fallback (estimated model token cost ₹0.0454).
- **Not verified in this run:** Official TMS live connectivity (no owner-confirmed base URL or authorized credentials were supplied), public Cloudflare/Render deployment, PostgreSQL integration services, and live Gemini tests. Prior Neon and evaluation results are historical evidence only; no external service was contacted during these checks.
- **BLOCKED:** Official TMS live verification has not been performed. No sandbox hostname is embedded; configure the owner-confirmed `DELLIVERY_TMS_BASE_URL` and authorized credentials before a separately approved smoke test. The Dellivery adapter never falls back to the mock.
- **Simulated:** Outbound WhatsApp delivery, pincode serviceability (in mock mode), and outbound voice calls are simulated and labeled clearly. The mock supports prepaid mode conversion; no payment-link capability is claimed.
- **Deployment status:** The [free competition demo deployment guide](DEPLOYMENT_GUIDE.md) selects Vercel Hobby, one Render Free backend with in-process synthetic Mock TMS, Neon Free, and optional Brevo Free HTTPS OTP. Cloudflare Pages remains an alternative. It has not been deployed or hosted-verified. Free-tier quota/sleep limits apply; OTP remains blocked until Brevo Free transactional access and a verified sender are configured. Vercel Hobby terms limit use to personal or non-commercial projects and allow submitted content to be used for AI/model training; confirm eligibility before deployment and use synthetic demo data only.
- **Screenshots:** UI screenshots captured in `docs/screenshots/` via Playwright (route-stubbed UI preview; see [TESTING.md](docs/TESTING.md)).

## Documentation Index
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [docs/discovery.md](docs/discovery.md)
- [docs/API.md](docs/API.md)
- [docs/SECURITY.md](docs/SECURITY.md)
- [docs/TESTING.md](docs/TESTING.md)
- [docs/MANUAL_ACCEPTANCE_TESTING.md](docs/MANUAL_ACCEPTANCE_TESTING.md)
- [docs/OFFICIAL_TMS_VERIFICATION.md](docs/OFFICIAL_TMS_VERIFICATION.md)
- [scripts/verify_official_tms.py](scripts/verify_official_tms.py)
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)
- [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md)
- [docs/REQUIREMENTS_TRACEABILITY.md](docs/REQUIREMENTS_TRACEABILITY.md)
- [docs/WALKTHROUGH_NOTES.md](docs/WALKTHROUGH_NOTES.md)
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)
- [docs/FINAL_AUDIT.md](docs/FINAL_AUDIT.md)
- [docs/LLM_RELIABILITY.md](docs/LLM_RELIABILITY.md)
- [docs/FINAL_PROJECT_STATUS.md](docs/FINAL_PROJECT_STATUS.md)
- [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md)
- [docs/AI_USAGE_LOG.md](docs/AI_USAGE_LOG.md)
