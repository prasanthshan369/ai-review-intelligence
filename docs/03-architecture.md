# Architecture + data flow: Agent 3 + Agent 4 (Step 6)

Date: 2026-12-07. Based on tech-stack-agent3-4.md. No code yet. Everything here is **[PROPOSAL]** unless marked [PDF].

## 1. System overview

```mermaid
flowchart LR
  UI[React approval UI / Swagger] --> API[FastAPI]
  XL[Input Excel] --> API
  API --> A3[Agent 3 graph]
  API --> A4[Agent 4 graph]
  A3 --> LLM[Gemini 3.8 Flash]
  A4 --> LLM
  A4 --> EMB[gemini-embedding-2]
  A4 --> QD[(Qdrant: responses)]
  A3 --> PG[(PostgreSQL)]
  A4 --> PG
  A4 --> PUB[Publisher: Mock GBP]
  API --> OUT[Output Excel]
  A3 -.traces.-> LS[LangSmith]
  A4 -.traces.-> LS
```

Docker Compose services: `api` (FastAPI), `postgres`, `qdrant`, `web` (optional React).

Two-layer design:
- `core/` = plain Python package: agents, prompts, schemas, guardrails, interfaces. No FastAPI import. (This is what OnusSync can reuse later.)
- `api/` = thin FastAPI layer: upload, jobs, approvals, Excel download.

Interfaces (swap without touching agents): `LLMProvider` (Gemini now), `Embedder`, `VectorStore` (Qdrant), `Publisher` (Mock now, GBP later).

## 2. Agent 3: Review sentiment + attribute intelligence

```mermaid
flowchart TD
  IN[Review row + brand config] --> CTX[Load attribute set: category defaults + brand custom attributes + hierarchy]
  CTX --> N1[Node 1: Review-level analysis]
  N1 --> N2[Node 2: Attribute-level analysis]
  N2 --> V[Validate: Pydantic + evidence check]
  V -->|ok| S[(Save analysis)]
  V -->|bad JSON / evidence not in review| R[Retry once] --> N2
  R -->|still bad| F[Mark Failed + error]
  S --> AGG[Batch aggregation: recurring + / - attributes per store and brand]
  AGG --> X[Excel: Sheet 1 Review Summary, Sheet 2 Attribute-Level Sentiment]
```

Key decisions:
- **Two calls, not one** [PDF: "two-level analysis"]. Node 1 gives overall sentiment, intent, complaint category, sarcasm/implicit notes. Node 2 gets Node 1 output + attribute set and returns one object per attribute.
- **Dynamic attributes**: prompt gets category defaults (PDF table for 5 categories) + brand custom attributes. The model may add a new attribute if the review clearly talks about it, marked `is_new=true`, mapped to the nearest parent. Unknown category -> model proposes attributes from business description.
- **Not mentioned = not output** [PDF rule 6/7]. No sentiment is guessed for missing attributes.
- **Evidence check (anti-hallucination)**: every attribute's evidence text must be found in the review (fuzzy match). If not, retry; still not -> drop that attribute and log it.
- **Star rating** is passed only as context [PDF]. Example test: 5-star sarcastic review must come out Negative/Mixed.
- **Attribute Importance** = how often the attribute appears across the batch for that store + sentiment weight. **Recommended Improvement Area** = from Node 2, only for Negative/Mixed.
- **Language**: review analysed in original language; output fields in English (for Excel).

## 3. Agent 4: Review auto-response (High priority) [PDF]

```mermaid
flowchart TD
  IN[Review row] --> SENT{Agent 3 analysis exists?}
  SENT -->|no| A3[Run Agent 3 Node 1 for sentiment + flags]
  SENT -->|yes| G
  A3 --> G
  G[Generate reply: brand tone, instructions, language, attributes, top-k similar past replies as 'avoid these'] --> E[Embed reply]
  E --> Q[Qdrant search: same store, then same brand]
  Q --> U{max similarity > threshold?}
  U -->|yes and tries < 3| G
  U -->|no| GR
  U -->|yes, tries = 3| GR
  GR[Guardrails: rules + LLM check] --> D{Sensitive or flagged or negative?}
  D -->|yes| P[Approval: Pending]
  D -->|no| AA[Auto-approve if brand allows, else Pending]
  P --> H[Human: approve / edit / reject]
  H -->|approved| PUB
  AA --> PUB[Publisher: Mock GBP]
  PUB --> ST[(Save status, store reply in Qdrant)]
```

Key decisions:
- **Uniqueness Score** = `1 - max_cosine_similarity` vs store + brand history. Threshold configurable per brand (default e.g. 0.85 similarity; tune with tests). Store and brand both checked [PDF B.2, B.3].
- **Regenerate with feedback**: the regenerate prompt includes the too-similar reply and says what to vary (opening, structure, vocabulary). Max 3 tries; if still similar, keep the most unique one and flag "low uniqueness" for human review. No random templates [PDF].
- **Templates** = style guidance (tone, sign-off, must/avoid phrases), not fixed text.
- **Language**: reply in review's language unless brand sets a preferred language [PDF rule 9].
- **Guardrails, 2 layers** [PDF C]:
  - Input-side (on review): detect legal / medical / financial / refund / abusive / PII -> sets `requires_approval` + reason.
  - Output-side (on reply): regex for phone/email/IDs, banned commitments (refund, compensation, "we will fix"), internal process words; LLM judge checks "argues? invents facts? promises?". Result: Passed / Flagged + reason.
- **Approval rule**: Negative, Mixed, any flag, or low uniqueness -> Pending. Positive + Passed -> auto-approve only if brand setting `auto_approve_positive=true` (default false for the demo, so human approval is visible).
- **History stored only after approval**, so rejected drafts don't pollute the uniqueness check. Drafts within the same bulk batch are also compared to each other (in-memory) so a batch of "Good / Excellent / Nice" reviews doesn't produce near-identical replies.
- **Publishing**: MockPublisher returns success / simulated failure; sets Publishing Status, Published Date, Error Details. Real GBP adapter = documented next step.

## 4. Pipeline (Agent 3 -> Agent 4)
Agent 4 reuses Agent 3's analysis (sentiment, attributes, complaint category) when present. Reply can mention what the customer actually liked/disliked. Same review data in one DB, so one Excel upload can run both.

## 5. Data model (PostgreSQL)

| Table | Main fields |
|---|---|
| brands | id, name, category, tone, instructions, style_templates (JSON), custom_attributes (JSON tree), uniqueness_threshold, auto_approve_positive, preferred_language |
| stores | id, brand_id, name, gbp_location_id, category |
| reviews | id (Review ID), store_id, text, star_rating, reviewer_name, review_date, language |
| review_analyses | review_id, overall_sentiment, overall_confidence, experience, key_topics, positives, negatives, intent, complaint_category, ai_analysis, processed_at |
| attribute_sentiments | id, review_id, attribute_id, attribute, parent_attribute, category, sentiment, confidence, feedback, evidence, importance, improvement_area |
| responses | id, review_id, text, language, uniqueness_score, attempts, guardrail_status, guardrail_reasons, approval_status, approved_by, publishing_status, published_at, error_details |
| jobs | id, type (analyze/respond), status, total, done, failed, input_file, output_file |

Qdrant collection `responses`: vector + payload {response_id, store_id, brand_id, language, created_at}.

## 6. API endpoints (FastAPI)

| Method + path | Purpose |
|---|---|
| POST /brands, GET /brands/{id} | Brand config (tone, attributes, threshold) |
| POST /reviews/upload | Upload Excel (PDF input columns) |
| POST /reviews | Add reviews via JSON (the "API" input) |
| POST /jobs/analyze | Run Agent 3 on reviews (background task) |
| POST /jobs/respond | Run Agent 4 in bulk (background task) |
| GET /jobs/{id} | Progress |
| GET /jobs/{id}/excel | Download output Excel |
| GET /responses?approval_status=Pending | Approval queue |
| POST /responses/{id}/approve, /reject, PATCH /responses/{id} (edit) | Human approval |
| POST /responses/{id}/publish | Publish via Publisher |

## 7. Folder structure

```
promanage-review-agents/
  core/
    agents/review_intelligence/   # Agent 3 graph, nodes, prompts
    agents/response_generator/    # Agent 4 graph, nodes, prompts
    guardrails/                   # rules.py, llm_check.py
    uniqueness/                   # embed + qdrant search + score
    attributes/                   # category defaults, hierarchy
    providers/                    # llm.py, embedder.py, vector_store.py, publisher.py
    schemas/                      # Pydantic models
    excel/                        # readers + writers (exact PDF columns)
  api/                            # FastAPI routers, db models, background jobs
  web/                            # minimal React (built last)
  tests/                          # unit + labelled eval set
  data/samples/                   # sample input Excel (5 categories, Tamil/Hindi rows, sensitive cases)
  docker-compose.yml, .env.example, README.md
```

## 8. Testing plan (summary)
- Agent 3: labelled set (~30 reviews, 5 categories, incl. sarcasm, implicit, 5-star-but-negative, Tamil/Hindi). Measure overall + attribute sentiment accuracy; JSON validity 100%.
- Agent 4: PDF case (Good / Excellent / Good Staff / Nice Service / Very Good Experience) must give unique replies above threshold; guardrail cases (refund, legal, medical, abusive, PII) must be Flagged; approval and publishing status transitions.

## 9. Honest limits (to put in README)
- GBP publishing is mocked (no API access).
- Background jobs use FastAPI tasks, not a queue; fine for assessment size.
- Accuracy numbers come from our small labelled set, not a production benchmark.

## Implementation notes (actual)
- **Agent naming & status**: **Review Sentiment & Attribute Intelligence Agent (Agent 3)** is **Implemented**; **Review Response Intelligence Agent (Agent 4)** (`response_generator/`, `guardrails/`, `uniqueness/`, `responses`, Qdrant) is **Pending (not yet implemented)**.
- **Real folders**:
  - `core/`: `config.py`, `logging_config.py`, `schemas/`, `llm/` (`GeminiClient`, `FakeStructuredLLM`, `StructuredLLM`, `errors.py`), `attributes/` (`AttributeCatalog`, `defaults.py`), `reviews/indexing.py`, `agents/review_intelligence/` (`prompts/`, `nodes/`, `graph.py`, `runner.py`, `batch.py`), `validation/evidence.py`, `aggregation/attributes.py`, `excel/` (`reader.py`, `writer.py`) — zero FastAPI or DB imports.
  - `api/`: `main.py`, `dependencies.py`, `schemas.py`, `routers/` (`review_intelligence.py` with hidden deprecated `/agent3` alias, `brands.py`), `services/` (`review_intelligence_jobs.py`, `review_intelligence_uploads.py`, `brands.py`), `db/` (`session.py`, `models.py`, `mappers.py`, `job_repository.py`, `review_repository.py`, `catalog_repository.py`, `agent3_repository.py`, `repositories.py` re-exports).
  - `migrations/`, `scripts/` (`export_openapi.py`, `make_sample_input.py`, `make_ui_sample.py`, `run_review_intelligence_excel.py`, `postgres-init/01-create-test-db.sql`), `tests/` (`unit/`, `integration/`), `data/` (`samples/`, `output/`), `docs/` (`explanations/`), `web/` (implemented React 19 + TypeScript + Vite dashboard calling `/review-intelligence/...` via `shared/api/reviewIntelligence.ts`).
- **Exact-match evidence (not fuzzy)**: `core/validation/evidence.py` checks normalized verbatim substring presence (`NFC` + collapsed whitespace + `casefold()`), not fuzzy matching (see [08-evidence-validator.md](explanations/08-evidence-validator.md)).
- **Drop-not-fail**: In `core/agents/review_intelligence/nodes/evidence_check.py`, attributes whose evidence fails validation after bounded retries, is omitted on correction, or hits `LLMError` during correction are dropped into `evidence_issues` while the review still completes with `RowStatus.Success` (only Node 1/Node 2 `LLMError`s mark a row `Failed`).
- **Importance = frequency**: `core/aggregation/attributes.py` computes `importance = round(mention_count / successful_reviews_of_business, 4)` across `RowStatus.Success` reviews per `business_name` (without sentiment weighting).
- **Real DB tables**: Implemented PostgreSQL tables for Review Sentiment & Attribute Intelligence (`jobs.type = "agent3"`) and brands are `brands`, `stores`, `brand_attributes` (separate table instead of JSON on `brands`), `jobs`, `reviews`, `review_analyses`, and `attribute_sentiments` (`responses` and Qdrant remain pending for Agent 4). See [12-database.md](explanations/12-database.md).
