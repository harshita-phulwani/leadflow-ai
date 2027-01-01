# LeadFlow AI

A local-first, agentic lead capture and qualification prototype for a technology-services business. Instagram-style and website-style webhook payloads become one CRM record; validated extraction informs a deterministic scoring and routing policy. All outbound messages and meeting slots are **simulated**, not sent to real people.

## Run locally

Python 3.11+ and a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn leadflow.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 for the demo dashboard and http://127.0.0.1:8000/docs for interactive API docs. Pick a sample and process it; inspect the CRM, activity, and simulated delivery. Hot leads can choose a simulated meeting slot. No credentials are needed in offline baseline mode.

### Enable actual LLM extraction

The default offline mode is a deterministic baseline, **not an LLM**. To use the versioned, schema-validated LLM prompts, export an OpenAI-compatible API key and endpoint. Do not commit secrets or submit real customer data.

```bash
export LEADFLOW_MODE=llm
export LLM_API_KEY='your-key-set-locally'
export LLM_BASE_URL=https://api.openai.com/v1
export LLM_MODEL=gpt-4.1-mini
# Optionally configure actual provider prices per million tokens:
export LLM_INPUT_USD_PER_M='...'
export LLM_OUTPUT_USD_PER_M='...'
uvicorn leadflow.api:app --host 127.0.0.1 --port 8000
```

The actual provider and model are configurable. The project has not yet been verified against a live provider; the retry and validation flow is exercised by mocked-provider tests. Never use demo credentials or real data in a public environment.

## Evaluate and test

```bash
python -m unittest discover -s tests -v
python -m eval.run --mode offline --output eval/results
# After setting a valid API key and model:
python -m eval.run --mode llm --output eval/live-results
```

The evaluator replays 30 labelled synthetic payloads into a fresh CRM per variant. It measures score and routing accuracy, per-class precision/recall and confusion matrix, field extraction, dedup/replay handling, latency, token use and configured actual cost. Results in `eval/results` are an honest **offline** baseline; live prompt comparison must be run before claiming LLM metrics. Variant v2 in offline mode adds typo/Hinglish support. Evaluation data is intentionally small and used during development, so its scores are not a claim of generalization.

## How it works

```mermaid
flowchart TD
  IG["Instagram-style webhook"] --> N["Validate & normalize"]
  WEB["Website form webhook"] --> N
  N --> D["CRM identity resolution & idempotency"]
  D --> R{"Opt-out / sensitive / injection?"}
  R -->|Opt-out| X["Opted-out; suppress all messaging"]
  R -->|Sensitive or injection| H["Human review; no automated contact"]
  R -->|Safe| A["Schema-validated LLM extraction"]
  A -->|Retry exhausted| Q["Error queue + human review"]
  A -->|Valid grounded facts| P["Deterministic score & finite-state policy"]
  P -->|Hot| B["Approved demo slot request"]
  P -->|Warm missing data| C["Ask up to 2 questions"]
  P -->|Warm complete| F["Template follow-up"]
  P -->|Cold| K["Park"]
  P -->|Low confidence| H
  B --> M["Simulated Teams / Meet booking"]
  C -->|No reply after 24h| K
  D --> S["SQLite CRM + masked activity log"]
  P --> S
  M --> S
  F --> S
  H --> S
  Q --> S
```

### Design decisions

- FastAPI is a small typed webhook/API layer; Pydantic enforces schema contracts. SQLite demonstrates durable relational state, constraints, atomic simulated outbox changes and easy local reproducibility. A production version would use managed PostgreSQL/Supabase and separate workers.
- An LLM extracts only facts grounded in the message, not the score, transitions, or external action. Deterministic scoring and guardrails keep business rules outside the prompt.
- Identity: casefolded email, international phone or Instagram handle; cross-source linking requires at least one shared identity. Ambiguous identity collisions are manually reviewed, not automatically merged. A repeated event ID replays the recorded result; same ID with changed payload is rejected. No external delivery happens outside the DB state machine in the prototype.
- At most two simulated outbound messages per lead and two questions per clarification. An unanswered clarification can be parked after 24h through `POST /api/maintenance/expire`. Opt-out is permanent in this prototype.
- Hot leads have buying intent, known need, budget, decision-maker, near-term timeline and reachable contact. Urgent but incomplete prospects stay warm and are asked for clarification or routed to human review. Explicit low-confidence, sensitive or adversarial cases do not trigger automatic contact.
- Business constraints are conservative: real provider calls need configurable API credentials; actual delivery and calendar integrations are not included. No claims of real meeting availability, prices or commitments. Approved template text does not include arbitrary lead messages.
- Input and model-derived facts are stored for CRM use; activity logs mask common email/phone/handle formats, but this is not comprehensive PII detection. The dashboard should only be run locally with synthetic data.
- The CRM is transactional. Retries are bounded, extraction failures go to review, delivery failures write an error queue, and unavailable SQLite produces a compact local dead-letter hash. The demonstration's synchronous extraction transaction trades throughput for simplicity; production should move network calls to a durable job queue and use a transactional outbox with idempotent downstream delivery.
- The confidence value is a heuristic completeness score, **not** a calibrated probability. A larger holdout dataset and human outcome feedback are necessary for calibration.

## API examples

```bash
curl -X POST http://127.0.0.1:8000/api/webhooks/website \\
  -H 'Content-Type: application/json' \\
  -d '{"submission_id":"demo-1","name":"Demo founder","email":"demo@example.test","message":"I am the founder. Need a chatbot, budget $6000, within 7 days."}'
curl -X POST http://127.0.0.1:8000/api/webhooks/instagram \\
  -H 'Content-Type: application/json' \\
  -d '{"event_id":"demo-2","sender":{"username":"demo_account","email":"demo@example.test"},"text":"Need a chatbot"}'
```

| Endpoint | Purpose |
|---|---|
| POST /api/webhooks/website | Website-shaped lead |
| POST /api/webhooks/instagram | Instagram-shaped lead |
| GET /api/leads | CRM list |
| GET /api/leads/{lead_id} | Details, audit, outbox, bookings |
| POST /api/leads/{lead_id}/book | Choose demo slot via body `{"slot":"demo-slot-a"}` |
| POST /api/leads/{lead_id}/close | Allowed terminal transitions |
| GET /api/errors | Error queue |
| POST /api/maintenance/expire | Park unanswered clarifications |
| GET /api/meta | Model mode, slots, policy limits |

## Deliverables

- [Workflow architecture](docs/architecture.md)
- [Prompt pack and schema](docs/prompt-pack.md)
- [Scoring rubric](docs/scoring-rubric.md)
- [Mini PRD](docs/mini-prd.md)
- [Offline evaluation report](eval/results/report.md) and [raw JSON results](eval/results/metrics.json)
- [Reflection](docs/reflection.md)
- [Demo walkthrough plan](docs/demo.md)

### Deployment and disclosure

Local dashboard is the working demo; hosting on ephemeral serverless storage without an external CRM is intentionally not claimed. Vercel would require a persistent managed database and authenticated API access, not merely pointing the SQLite app at a serverless filesystem. A demo video is still a required submission artifact.

AI coding assistance: ChatGPT/Codex assisted with the design, implementation, synthetic dataset, tests, documentation, and initial debugging of this prototype. The candidate must personally review the code, run live model evaluation using their key, understand every decision, and disclose the assistance during the assignment submission and walkthrough. No statement of solo authorship or live-provider success is implied.
