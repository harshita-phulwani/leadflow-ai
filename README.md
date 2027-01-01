# LeadFlow AI

A local-first agentic lead automation workflow for a technology-services business. Simulated Instagram DMs and website webhooks enter one CRM, an extraction agent returns structured facts, deterministic policy scores and routes, and an auditable simulator handles follow-ups or human review.

## Quick start
Python 3.11+:
```bash
python -m venv .venv
source .venv/bin/activate # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn leadflow.api:app --host 127.0.0.1 --port 8000
```
Open [dashboard](http://127.0.0.1:8000) or [Swagger API](http://127.0.0.1:8000/docs). Presets exercise Hot, Warm, Cold, adversarial and opt-out cases. Choose a simulated consultation slot and inspect the audit trail; replay the last event to verify idempotency.

## Real LLM, free-tier option
The default **offline baseline is deterministic, not an LLM**. The real extraction adapter supports OpenAI-compatible models and validates JSON with Pydantic, repairs malformed output, and falls back to human review after bounded retries. For Groq (developer free tier subject to model availability and rate limits):
```bash
export LEADFLOW_MODE=llm
export LLM_BASE_URL=https://api.groq.com/openai/v1
export LLM_MODEL=openai/gpt-oss-20b
export LLM_API_KEY='YOUR_KEY_FROM_GROQ'
uvicorn leadflow.api:app --host 127.0.0.1 --port 8000
```
Use your own key from [Groq Console](https://console.groq.com/keys). Never put keys in source code. The API key should only be set in the environment or a GitHub Actions repository secret. To choose a different compatible model, change endpoint and model. Optional prices `LLM_INPUT_USD_PER_M` and `LLM_OUTPUT_USD_PER_M` yield token-based cost; when absent cost is reported unknown, not invented. See [Groq JSON output docs](https://console.groq.com/docs/structured-outputs).

## Evaluation and testing
```bash
LEADFLOW_DB=:memory: python -m unittest discover -s tests -v
python -m eval.run --mode offline --output eval/results
python -m eval.run --mode llm --output eval/live-results # after setting key
```
The labelled 30-case dataset qualifies Hot/Warm/Cold, ambiguous, duplicate/replay, adverse, and noisy leads. Reports include accuracy, per-class precision/recall, confusion matrix, field and routing accuracy, duplicate correctness, latency and cost. The two versioned prompts are used in live mode; **the committed offline results compare two deterministic baseline variants**, not actual model performance. Mocked tests prove repair and timeout handling. A live comparison requires a valid provider key and quota; no fake model measurements. In GitHub Actions, run the **Live LLM evaluation** workflow after adding repository secret `LLM_API_KEY`. It uploads actual JSON/report artifacts. For key-free actual inference, **[Key-free Ollama evaluation](https://github.com/harshita-phulwani/leadflow-ai/actions/workflows/ollama-eval.yml)** uses Qwen2.5 1.5B through an OpenAI-compatible localhost API on a standard public GitHub runner; it reports actual provider outcomes and uploads the generated metrics/report as a workflow artifact after a successful run. No API secret or paid hosted LLM is needed. See the workflow run for its actual status and download its artifact; no live results are claimed until it succeeds.

## Architecture
```mermaid
flowchart LR
  IG[Instagram DM webhook] --> N[Normalize and validate]
  W[Website form webhook] --> N
  N --> D[Identity resolution and event idempotency]
  D --> G{Guardrail}
  G -->|Opt-out| O[Suppress contact]
  G -->|Sensitive or injection| H[Human review]
  G -->|Safe| A[Schema-validated extraction]
  A -->|Retries exhausted| E[Error queue]
  E --> H
  A -->|Validated facts| S[Score and transition policy]
  S -->|Hot| B[Offer simulated Meet slots]
  S -->|Warm| Q[Clarify or follow up]
  S -->|Cold| P[Park]
  S -->|Low confidence| H
  B --> M[Simulated meeting choice]
  Q -->|No reply after 24h| P
  O & H & M & P --> CRM[(SQLite CRM and masked audit)]
```

## Decisions and assumptions
- FastAPI and Pydantic make API and output boundaries explicit; SQLite is accepted in the assignment and enables transactional local storage. A real production deployment would use managed PostgreSQL/Supabase and authentication.
- AI only extracts. Scoring weights, valid status transitions, safety checks, opt-out, message cap, approved templates, booking slots and actions are code-controlled.
- Identity links normalized email, phone, or Instagram handle. Indian 10-digit phone input defaults to +91; use international digits elsewhere. Cross-channel dedup requires a shared identity; ambiguous collisions go to human review. Event IDs are namespaced by source and their payload hashes checked on replay.
- Two automated messages maximum per person, at most two clarification questions. Repeated booking offers are suppressed. Unanswered clarification can be parked after 24 hours using the maintenance endpoint. The prototype does not automatically deliver messages or schedule background jobs.
- All leads have scores and reasons, even blocked safety cases. High-confidence, fully qualified hot leads go to simulated booking. Confidence is a completeness heuristic, not calibrated probability.
- Only synthetic data in public artifacts. Model sees masked message. Logs mask common email, phone and handle patterns; not exhaustive PII detection. A public production CRM requires authentication, access controls and retention.
- SQLite errors are retried three times; an unavailable DB writes a compact event-hash dead-letter file. Malformed output/timeout retries and simulated delivery failure lead to human review. No external side effects occur in the transaction.
- Real delivery/booking intentionally simulated to avoid false claims, spam and calendar credentials. UI is local by default; Vercel with ephemeral SQLite alone would not be durable, so the local demo video fulfills the assignment's deployment-or-video option. See [deployment note](docs/deployment.md).
- No secrets included in code or dataset.

## API
| Method | Endpoint | Purpose |
|---|---|---|
| POST | /api/webhooks/website | website payload |
| POST | /api/webhooks/instagram | Instagram payload |
| GET | /api/leads | CRM list |
| GET | /api/leads/{lead_id} | history, outbox, bookings |
| POST | /api/leads/{lead_id}/book | choose demo slot |
| POST | /api/leads/{lead_id}/close | validate closing transition |
| POST | /api/maintenance/expire | expire unanswered clarifications |
| GET | /api/errors | error queue |
| GET | /api/meta | active mode/model and policy limits |

```bash
curl -X POST http://127.0.0.1:8000/api/webhooks/website -H "Content-Type: application/json" -d '{"submission_id":"demo-1","name":"Demo founder","email":"demo@example.test","message":"I am the founder. Need a chatbot, budget $6000, within 7 days."}'
curl -X POST http://127.0.0.1:8000/api/webhooks/instagram -H "Content-Type: application/json" -d '{"event_id":"demo-2","sender":{"username":"demo_account","email":"demo@example.test"},"text":"Need a chatbot"}'
```

## Deliverables
- [Architecture](docs/architecture.md)
- [Prompt pack + JSON schema](docs/prompt-pack.md), [schema.json](docs/schema.json)
- [Scoring rubric](docs/scoring-rubric.md)
- [Mini PRD](docs/mini-prd.md)
- [Evaluation report](eval/results/report.md), [structured JSON](eval/results/metrics.json), [synthetic dataset](eval/dataset.json)
- [Reflection](docs/reflection.md)
- [Demo walkthrough](docs/demo.md) and [3:30 captioned API demo video](https://github.com/harshita-phulwani/leadflow-ai/raw/refs/heads/main/docs/leadflow-demo.mp4) (actual local API responses; offline mode and simulated delivery)

**AI assistance disclosure:** ChatGPT/Codex assisted with architecture, coding, synthetic dataset, tests, documentation and debugging. This is an AI-assisted prototype; the candidate must personally review the implementation and be able to explain it. The submission should disclose AI assistance as required by the brief.
