# Project Technical Documentation

**Project:** AI Review Intelligence (ProManage technical assessment)
**Scope:** PDF Agent 3, *Review Sentiment & Attribute Intelligence Agent* (`review_intelligence`), and PDF Agent 4, *Review Response Intelligence Agent* (`response`).
**Date:** 2026-12-09
**Companion documents:** `PROJECT_ASSESSMENT_REPORT.md` (status and results), `REQUIREMENT_COVERAGE.md` (requirement-by-requirement matrix).

## Status labels

| Label | Meaning |
|---|---|
| **Implemented** | Built and covered by automated tests (Gemini and embeddings replaced by test doubles). |
| **Mock** | Works end to end against a stand-in; no real external system is called. |
| **Not live-tested** | Built and unit-tested, but not run against the real external service at the stated scale. |
| **Pending** | Not built. |

---

## 1. Architecture

| Layer | Technology | Location |
|---|---|---|
| Agents (business and LLM logic, no FastAPI imports) | Python 3.11, Pydantic v2, LangGraph, Google Gemini (structured JSON) | `core/` |
| Vector history for reply uniqueness | Qdrant (local file mode by default), `gemini-embedding-2` | `core/agents/response_generator/vector_store.py` |
| API | FastAPI, background tasks, PostgreSQL + Alembic | `api/` |
| Frontend | React + TypeScript + Vite, Tailwind v4, TanStack Query/Table, Recharts | `web/` |

Every LLM caller depends on the `StructuredLLM` protocol, so tests run with a deterministic fake. Prompts live in `prompts/` folders; validation, aggregation and Excel I/O are pure Python.

---

## 2. Upload flow (single upload page)

There is **one upload page** (`/`, nav label **Upload**, `web/src/features/upload/UnifiedUploadCard.tsx`). The user drops any `.xlsx` file (max 5 MB); the backend detects its format. **Implemented.**

1. `POST /response/uploads` stores the file, runs `core/excel/workbook_detection.py:detect_workbook`, and validates rows. It returns `detected_kind`:
   - `raw_reviews`: a review sheet with the PDF section 4 input columns (Review ID, GBP Location ID, Business Name, Brand Name, Business Category, Review Text, Star Rating, Reviewer Name, Review Date).
   - `agent3_export`: a workbook produced by Agent 3 (sheets `Review Summary` and `Attribute-Level Sentiment`).
2. `POST /response/uploads/{upload_id}/start` runs the flow for that format (`api/services/response_uploads.py:start_response_upload`).
3. `GET /response/uploads/{upload_id}` reports progress while the UI polls.

Errors are returned as readable messages: 413 (over 5 MB), 415 (not `.xlsx`), 422 (missing columns or no valid rows, with row errors), 409 (upload already started).

### 2.1 Raw reviews flow

| Auto-reply toggle | What runs | Where the user lands |
|---|---|---|
| **OFF (default)** | Agent 3 only (background job) | **AI Review** results page for that job |
| **ON** | Agent 3, then Agent 4 on the finished analysis (`_orchestrate_raw_upload`) | **AI Responses** page once replies exist |

The toggle default is `auto_generate_replies=false` in the API schema (`api/schemas.py`) and in the UI. The user's choice is remembered per browser in `localStorage` (`ari.autoGenerateReplies`). If Gemini is not configured, a raw upload returns 503 instead of starting.

### 2.2 Agent 3 output flow

An uploaded Agent 3 export is imported into the database as a completed Agent 3 job (no Gemini call). The user then picks:

- **View Analysis** (`mode=view`): opens the AI Review dashboard for the imported job.
- **Generate Replies** (`mode=replies`): starts Agent 4 on the imported analysis and opens AI Responses.

### 2.3 Sample data

"Try with sample data" runs the same pipeline (upload, job, database, approval, mock publish) with the **fake LLM and fake embeddings**. It never calls Gemini. **Mock (by design).**

---

## 3. Agent 3: Review Sentiment & Attribute Intelligence

**Status: Implemented.** Code: `core/agents/review_intelligence/`.

- LangGraph pipeline: `review_level` (overall sentiment, intent, complaints) → `attribute_level` (per-attribute sentiment, confidence, feedback) → `evidence_check` (evidence must appear in the review text; one correction retry).
- Dynamic attributes: defaults for 5 industries, category aliases, brand custom attributes with hierarchy (`core/attributes/`), and model-proposed attributes for unknown categories.
- Batch aggregation: attribute importance (frequency), recurring positive/negative attributes, not-mentioned attributes (`core/aggregation/`).
- Excel output: two sheets, `Review Summary` and `Attribute-Level Sentiment`, in the exact PDF column order (`core/excel/writer.py`).

**Endpoints (`/review-intelligence`):** `POST /jobs/excel`, `POST /jobs`, `GET /jobs/latest` (most recent completed job, 404 if none), `GET /jobs/{job_id}`, `GET /jobs/{job_id}/results` (409 until finished), `GET /jobs/{job_id}/excel`, `GET|POST /brands/{brand_name}/attributes`. The old `/agent3/...` prefix is a hidden, deprecated alias.

The **AI Review** page (`/results`) opens the latest completed job via `GET /review-intelligence/jobs/latest` when no job id is given.

---

## 4. Agent 4: Review Response Intelligence

**Status: Implemented** (GBP publishing and GBP import are **Mock**). Code: `core/agents/response_generator/`.

- Input context: the stored Agent 3 analysis of each review.
- LangGraph loop: `context` → `generate` → `evaluate` (uniqueness + rule guardrails + Gemini judge) → regenerate with feedback, up to `RESPONSE_MAX_ATTEMPTS` (default 3).
- Uniqueness: embeddings compared against the same store (brand + GBP Location ID), other stores of the same brand, and the current batch in Qdrant. Threshold `RESPONSE_SIMILARITY_THRESHOLD` (default 0.85, per-brand override). Generic phrases also trigger regeneration.
- Guardrails (`core/guardrails/`): regex/keyword rules for English plus selected Tamil and Hindi patterns (refund promises, legal/medical/financial complaints, abuse, PII, invented commitments, promotion, internal processes), then an LLM judge. Edited replies are re-checked.
- Brand voice: tone, guidelines, vocabulary, phrases to avoid, templates (style only), configured in **Brand Profile**.
- Bulk: same brand runs in order, different brands concurrently; already-published reviews are skipped.
- Excel output: 11 PDF columns plus a `Review Notes` sheet (`core/excel/response_writer.py`).

### 4.1 Human approval and publishing

- Every generated reply is stored as **Pending**. Publishing requires an explicit **Publish** action, and only **Approved** replies can be published (`core/agents/response_generator/approval.py:ensure_publishable`). Nothing is published automatically.
- Reviewers can edit (guardrails re-run), approve, reject with a reason, or **regenerate** in **AI Responses**. Regenerate (`POST /responses/{id}/regenerate`) works only on the current, non-Approved, non-Published reply: it creates a new version and keeps the old one as superseded history (`GET /responses/{id}/history`). Versions and job links live in `responses` (`version`, `is_current`, `superseded_*`) and `job_responses` (migration `0004_response_versioning`).
- Re-running reply generation never overwrites Approved, Published, Rejected or edited replies; if nothing is left to generate, `POST /jobs` returns `200` as a no-op.
- Negative, Mixed, Flagged and low-uniqueness replies always need human approval. A brand setting `auto_approve_positive` (global `RESPONSE_AUTO_APPROVE_POSITIVE`) can pre-approve clean positive replies; it is **off by default**, and even then publishing stays a manual action.
- Publishing uses `MockGBPPublisher` (`core/publishing/mock_publisher.py`): **Mock**. No network call; it returns a fake id `mock-gbp-reply-…`. A blank GBP Location ID fails, as the real API would. Publish status, date, errors and history are stored and failed publishes can be retried.

**Endpoints (`/response`):** `POST /uploads`, `POST /uploads/{id}/start`, `GET /uploads/{id}`, `GET /template`, `POST /jobs`, `GET /jobs/{id}`, `GET /jobs/{id}/results`, `GET /jobs/{id}/excel`, `GET /responses`, `GET|PATCH /responses/{id}`, `GET /responses/{id}/history`, `POST /responses/{id}/approve|reject|regenerate|publish`, `GET /brand-voices/{brand_name}`, `PUT /brand-voices`, `GET /gbp/locations` and `POST /gbp/import` (**Mock**, local fixture).

---

## 5. Frontend navigation

| Nav label | Route | Purpose |
|---|---|---|
| **Upload** | `/` | Single upload page, format detection, auto-reply toggle, sample data |
| **AI Review** | `/results`, `/results/:jobId` | Agent 3 dashboard: charts, review table, evidence drawer, Excel download |
| **AI Responses** | `/responses` | Agent 4 approval queue, edit/approve/reject/regenerate/publish, version history, publishing history |
| **Brand Profile** | `/brands` | Brand dropdown, custom attributes and brand voice (tone, language, guidelines, word chips, similarity slider, auto-approve switch) |

Access is a shared demo passcode exchanged for a JWT. This is demo access control, not user accounts or roles.

---

## 6. Configuration (key settings, see `.env.example`)

| Setting | Default | Purpose |
|---|---|---|
| `LLM_MODE` | `gemini` (`fake` for tests) | Real Gemini or deterministic fake |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` in `.env.example` | Generation, analysis and judge model |
| `RESPONSE_EMBEDDING_PROVIDER` | `gemini` (`fake` for tests) | Real embeddings or hashed test embedder |
| `RESPONSE_SIMILARITY_THRESHOLD` | `0.85` | Uniqueness threshold |
| `RESPONSE_MAX_ATTEMPTS` | `3` | Regeneration limit |
| `RESPONSE_AUTO_APPROVE_POSITIVE` | `false` | Pre-approve clean positive replies |
| `RESPONSE_QDRANT_URL` | unset (local file mode) | Qdrant server mode (**Not live-tested**) |

---

## 7. Running the checks

```bash
.venv/bin/pytest -q
TEST_DATABASE_URL=postgresql+psycopg://<user>:<password>@localhost:5432/<test_db> .venv/bin/pytest -q -m db
.venv/bin/ruff check . && .venv/bin/mypy core && .venv/bin/mypy api
cd web && npm run lint && npm run typecheck && npm run build && npm test
```

Results for the current tree are in `PROJECT_ASSESSMENT_REPORT.md`.
