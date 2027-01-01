# Mini PRD: LeadFlow AI

**Problem.** A small technology-services business receives website and Instagram inquiries. Manual triage loses promising leads, duplicates contact records, and produces inconsistent follow-up.

**Users.** Sales coordinator (triage and handover), reviewer (sensitive/uncertain cases), owner (pipeline performance), synthetic prospective customer (consultation selection).

**MVP workflow.** Validate two source payloads, normalize and deduplicate by shared identity, qualify with schema-validated extraction, persist facts/status/history, score with deterministic weighted rules, and route to approved simulated consultation/follow-up/parking or human review. The operator sees records, qualification fields, confidence, activity, outbox and error queue. Synthetic demo includes replay and booking. The AI may never promise availability or price, override contact suppression, alter workflow policy, or send arbitrary messages.

**Success metrics.** Speed-to-lead (capture to action p50/p95); Hot recall target ≥90% on a fresh labelled holdout; routing accuracy ≥95%; duplicate/replay correctness ≥99%; automated contact to opted-out users = 0; handover acceptance rate (accepted / handed over) and time-to-review; eventual conversion and false-hot rate. These are target KPIs, not real production measurements. The current evaluation reports measured synthetic workflow results only.

**Scope boundaries.** Meta integration and real calendar/email delivery are intentionally simulated. A reviewer owns sensitive/low-confidence cases; real human acceptance, scheduling and consent flows need authenticated role-based UI, real calendar availability and durable workers. Synthetic data only.

**Risks and mitigations.** Prompt injection: untrusted boundary and code-owned routes. Hallucination: schema/evidence validation, constrained templates. Duplicate and retry: unique identity and event keys; transactions. PII: minimal fields, masked audit, opt-out suppression. Free-tier LLM quota: backoff, failure queue and safe review. Drift: evaluate on new examples and collect reviewer labels. Production adoption requires access control, retention, monitoring and human feedback loop. Lead qualification does not judge people by protected characteristics.
