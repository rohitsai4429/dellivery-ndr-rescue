# Defect Resolution Report

## Resolved in this correction
- Added separate administrator and customer login routes and dashboards.
- Added signed, HttpOnly customer sessions and backend customer-account authorization.
- Added customer-owned shipment and conversation queries so arbitrary IDs are rejected.
- Removed unsupported 12.4% and 14.8% dashboard trend values.
- Added an idempotent synthetic seed for 100 shipments, 20 customers, five brands, five NDR reasons, four languages, and varied states.
- Preserved existing operations tenant session and tenant-scoped APIs.
- Removed the casual greeting and unsupported emoji from the operations overview.
- Preserved human takeover, STOP, confirmation, TMS idempotency, and synchronized polling behavior.

## Root-cause areas
- Public AWB/demo chat records were not linked to authenticated customer ownership.
- The root route combined landing and operator access instead of separate portals.
- Dashboard UI exposed hardcoded trend values.
- The data model lacked a persistent customer identity and ownership link.

## Remaining verification blockers
- Browser evidence must be captured in a running environment with PostgreSQL and browser automation.
- Official TMS connectivity and live payment capabilities remain unverified and intentionally blocked.
- Live WhatsApp and outbound voice remain simulated.
