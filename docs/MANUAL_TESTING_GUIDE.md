# Manual Testing Guide

## Start the application
1. Apply migrations: `cd backend && .\.venv\Scripts\alembic.exe upgrade head`
2. Seed synthetic data: `cd backend && .\.venv\Scripts\python.exe scripts\seed_demo.py`
3. Start the backend on port 8000 and frontend on port 5173.

## Synthetic accounts
- Customer 1: `customer01@synthetic.local` / `DemoPass01!`
- Customer 2: `customer02@synthetic.local` / `DemoPass02!`
- Administrator: use the tenant key configured in `OPERATIONS_TENANT_KEYS`.

Synthetic shipments use AWBs `SYNTH-DEMO-0001` through `SYNTH-DEMO-0100`.

## Required browser checks
1. Open `/`, then verify separate administrator and customer login choices.
2. Sign in as Customer 1 and verify only that customer's assigned shipments are visible.
3. Attempt to open Customer 2's conversation URL; access must be denied.
4. Sign in as the administrator and verify shipment search, filters, detail drawer, takeover, manual reply, and return-to-AI.
5. Test STOP and verify the shipment remains opted out after refresh.
6. Test rescheduling, address correction, invalid pincodes, prepaid conversion, RTO, and human support.
7. Open a second browser session for operator takeover and verify synchronized messages.
8. Refresh both sessions and verify persisted message history.

The official TMS remains blocked until live provider connectivity is independently verified. Demo payment links are simulated.
