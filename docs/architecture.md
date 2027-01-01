# Workflow and reliability architecture

```mermaid
flowchart TD
  A[Instagram-style DM] --> N[Validate and normalize]
  B[Website form] --> N
  N --> I[Check event ID + hash / resolve identity]
  I --> G{Guardrails}
  G -->|Opt-out| O[Suppression]
  G -->|Sensitive/injection/collision| H[Human review]
  G -->|Safe| L[LLM schema extraction / offline baseline]
  L -->|Malformed or timeout| R[Bounded retry + repair]
  R -->|Exhausted| E[Error queue]
  E --> H
  L --> S[Deterministic weighted rubric]
  R -->|Success| S
  S -->|Hot| T[Offer demo slots]
  S -->|Warm| Q[Clarify / follow-up]
  S -->|Cold| P[Park]
  S -->|Low confidence| H
  T --> M[Simulated selection and confirmation]
  Q -->|24h no reply| P
  M & P & O & H --> C[(SQLite CRM: leads, identities, events, audit, outbox, bookings, errors)]
```

**Boundary:** All routes and status transitions are code, not prompts. The model accepts a masked untrusted text message and returns Facts only. Lead identity matching and webhook idempotency use primary keys; writes and simulator delivery bookkeeping commit atomically. Cross-source collisions with multiple candidate identities go to human review (not merged). SQLite uses a lock and transactional writes; DB failures retry before a hash-only local dead-letter entry. In production, use Postgres transactions, independent worker jobs, external idempotent outbox, a durable error queue and log redaction policies.

**Status model:** New → Qualifying → Scored → Awaiting Reply / Follow-up Sent / Booking Offered / Parked / Handed Over. Booking Offered → Booked → Closed. Active non-terminal leads can re-enter qualification on new data. Opted-out is terminal and suppresses all messages. All transitions are checked against a finite state transition table.
