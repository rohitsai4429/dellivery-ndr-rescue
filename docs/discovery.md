# Dellivery NDR Rescue — Client Discovery

## 1. Problem Statement

Dellivery serves approximately 2,000 D2C brands. Around 18% of COD shipments fail during the first delivery attempt. Manual customer outreach creates operational delays, low contact rates and avoidable Return-to-Origin (RTO) costs of ₹150–₹200 per shipment.

## 2. Stakeholders

| Stakeholder | Primary Requirement |
|---|---|
| Operations Head | Reduce RTO rates and operational costs |
| TMS Engineer | Reliable, secure and idempotent integrations |
| NDR Desk Lead | Multilingual automation and human takeover |
| Customers | Convenient delivery resolution in their preferred language |
| D2C Brands | Improved delivery success and reduced losses |

## 3. Current Workflow

Failed delivery → NDR recorded in TMS → Manual customer outreach → Customer response collection → Manual TMS update → Re-attempt or RTO.

Key challenges include delayed outreach, language barriers, repetitive manual work, inconsistent data collection and duplicate shipment updates.

## 4. Proposed Solution

A multilingual, stateful AI agent that consumes NDR events, contacts customers through a WhatsApp-style interface, validates customer responses, confirms structured resolutions and performs reliable TMS write-backs.

An operations console provides shipment timelines, performance metrics and human intervention capabilities.

## 5. Success Metrics

| Metric | Pilot Target |
|---|---|
| RTO rate | Reduce from 31% to below 24% |
| Re-attempt success | Above 70% |
| Initial customer outreach | Within 30 minutes |
| Median resolution time | Below 2 hours |
| Cost per rescued shipment | ₹10 or less |
| Duplicate shipment updates | Zero |
| Opt-out compliance | 100% |

These are pilot targets, not measured production results.

## 6. Project Scope

- NDR ingestion through TMS polling.
- English, Hindi, Hinglish and Tamil conversations.
- Delivery rescheduling, address correction, prepaid conversion and RTO confirmation.
- Customer confirmation and single-reminder workflow.
- Reliable, idempotent TMS write-backs.
- Operations dashboard, shipment timeline and human takeover.
- PII protection, opt-out enforcement and evaluation harness.
- Brand-specific configuration.

## 7. Out of Scope

- Physical delivery and fleet management.
- Refund processing and discount authorization.
- Direct collection of customer payment credentials.
- Replacement of the existing TMS.
- Production WhatsApp Business integration for the initial pilot.

## 8. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| TMS failures and rate limits | Bounded retries, backoff and rate limiting |
| Duplicate write-backs | Persistent idempotency keys and reconciliation |
| Incorrect AI decisions | Deterministic validation and customer confirmation |
| PII exposure | Masked prompts, logs and restricted access |
| Language ambiguity | Clarification and human escalation |
| Customer non-response | Single reminder followed by escalation |
| Sandbox unavailability | Isolated integration adapter and local simulator |

## 9. Pilot Rollout

Begin with controlled shipment groups, measure actual delivery outcomes against historical baselines, review failed conversations and gradually expand automation after validating reliability, safety and operational performance.