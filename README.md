# GBP Review Intelligence

Review intelligence and auto-response system for Google Business Profile (GBP) reviews based on the ProManage GBP assessment.

- **Agent 3 (Review Intelligence)**: **Implemented** — two-level review & attribute sentiment analysis (LangGraph + Google Gemini structured JSON), deterministic verbatim evidence validation, batch importance aggregation, 2-sheet Excel import/export, PostgreSQL persistence, FastAPI endpoints, and a React + TypeScript dashboard.
- **Fake LLM Mode (`LLM_MODE=fake`)**: **Mock (dev/UI testing only)** — swaps Gemini for deterministic keyword/star-rating heuristics in `api/` so you can exercise the UI without API quota.
- **Agent 4 (Review Response Intelligence)**: **Implemented** — contextual reply generation (Gemini), embedding uniqueness engine (Qdrant, brand + store + batch), rule + LLM guardrails, human approval workflow (approve / reject / edit), PostgreSQL persistence, `/response/` API (including unified `/` upload detection for Agent 3 v2 exports & raw reviews with optional auto-chain), Excel output and CLI. GBP publishing is **Mock** (no GBP API access). Live Gemini validated on a 2-review CLI run only; larger live batches are `Not live-tested`. Approval UI screens are **Implemented** in `web/` (browser-checked in fake mode).

---

## Architecture & End-to-End Workflow

```mermaid
flowchart LR
  IN["Input: .xlsx / JSON API / Mock GBP Source / React UI"] --> API["FastAPI (api/)"]
  CLI3["CLI: run_review_intelligence_excel.py"] --> B3["Agent 3 Batch Runner (core/)"]
  CLI4["CLI: run_response_excel.py (Agent 3 -> 4)"] --> B3
  API --> B3
  B3 --> G3["Agent 3 LangGraph: review_level -> attribute_level -> evidence_check"]
  G3 --> LLM["GeminiClient (real) or FakeStructuredLLM (mock)"]
  G3 --> AGG["Attribute Importance, Recurring +/- & Not-Mentioned (A.6)"]
  AGG --> PG[("PostgreSQL: brands, stores, reviews, analyses, responses, brand_voices")]
  PG --> B4["Agent 4 Bulk Runner (same-brand sequential)"]
  B4 --> G4["Agent 4 LangGraph: context -> generate -> evaluate -> finalize"]
  G4 --> LLM
  G4 --> EMB["GeminiEmbedder or FakeEmbedder (mock)"]
  G4 --> QD[("Qdrant: responses collection (brand/store history)")]
  G4 --> PUB["MockGBPPublisher (mock) -> Publishing History"]
  API --> OUT["JSON + Agent 3 & Agent 4 Excel Exports (.xlsx)"]
```

1. **Ingest & Validate**: The React UI (`/`), FastAPI (`/review-intelligence/jobs[/excel]`), Mock GBP import (`/response/gbp/import`), or CLI accepts reviews. `core/excel/reader.py` validates headers, required fields, star ratings (`1–5`), ISO/Excel dates, and duplicate `review_id`s, returning `ReviewInput` rows plus `RowError` entries (without leaking review text).
2. **Create Pending Job (API path)**: `api/services/review_intelligence_jobs.py::start_job` upserts brands, stores, and reviews into PostgreSQL and commits a `pending` `Job` (`jobs.type = "agent3"`) before returning `202 Accepted` with `job_id`, then schedules `run_job` via FastAPI `BackgroundTasks`.
3. **Run Agent 3 LangGraph (`core/agents/review_intelligence/`)**:
   - **Node 1 (`analyze_review`)**: Analyzes overall review sentiment, confidence, topics, positive/negative aspects, complaint categories, customer intent, and AI analysis (star rating as supporting context only; writes English output even for Tamil/Hindi/mixed reviews).
   - **Node 2 (`analyze_attributes`)**: Loads category defaults + brand custom attributes (`AttributeCatalog`), extracts mentioned attributes only, and normalizes names/parents against the catalog.
   - **Node 3 (`validate_and_correct`)**: `core/validation/evidence.py::check_evidence` verifies normalized verbatim substrings in the review; failing quotes get bounded retries (`EVIDENCE_CORRECTION_RETRIES`) and are dropped into `evidence_issues` if still ungrounded.
4. **Aggregate & Persist Agent 3 Results (`core/aggregation/`)**: `run_agent3_batch` processes reviews with bounded concurrency (`REVIEW_INTELLIGENCE_CONCURRENCY`), isolates row failures (`RowStatus.Failed`), computes per-business `AttributeImportance` (`mention_count / successful_reviews_of_business`), recurring themes (`RECURRING_MIN_MENTIONS`), and PDF A.6 unmentioned attributes (`not_mentioned_by_review`). The UI polls `GET /review-intelligence/jobs/{job_id}` every 2s, displays `/results/:jobId`, and exports `review_intelligence_<job_id>.xlsx`.
5. **Run Agent 4 Pipeline & Approval Workflow (`core/agents/response_generator/`)**: From `/results/:jobId` (**Generate replies** CTA -> `POST /response/jobs`) or CLI (`scripts/run_response_excel.py`), Agent 4 reuses Agent 3 analysis, builds `ResponseContext` (brand voice, advisory language hint, refund/sensitive review guardrails, Qdrant history), and runs a LangGraph loop (`context -> generate -> evaluate -> generate | finalize`) checking brand/store/batch uniqueness, generic phrases, English/Tamil/Hindi regex rules, Unicode script consistency (`Unexpected Script`), and the optional LLM judge. Kept replies store as `Pending` in Qdrant + PostgreSQL (`responses`, `jobs.type = "response"`), enter `/responses` for Approve / Edit & re-check / Reject / **Publish (Mock)**, and export `responses_<job_id>.xlsx` (`Review Responses` + `Review Notes`).

### Agent 3 → Agent 4 → Human Approval (reviewer quick view)

```mermaid
flowchart LR
  U["Upload reviews (.xlsx / JSON / Mock GBP)"] --> A3["Agent 3: sentiment + attributes + evidence"]
  A3 --> R["/results/:jobId (charts, table, Excel)"]
  R -->|Generate replies| A4["Agent 4: context → generate → uniqueness + guardrails → finalize"]
  A4 --> P["Pending (needs human review)"]
  A4 -->|routine positive + brand opted in| AA["Approved (auto)"]
  P -->|Approve| AP["Approved"]
  P -->|Reject| RJ["Rejected"]
  P -->|Edit| P
  P -->|Regenerate| V["New version (Pending); old version kept in history"]
  RJ -->|Regenerate| V
  AP -->|Publish| PUB["Published (Mock GBP)"]
  AA -->|Publish| PUB
```

- Every reply is **Pending** for a human unless it is a routine positive reply that passed all guardrails **and** the brand turned on auto-approve. Flagged, negative and mixed replies always need a person.
- **Edit** re-runs the uniqueness and guardrail checks on the edited text before it can be approved.
- **Regenerate** (`POST /response/responses/{id}/regenerate`) is allowed only for the current, non-Approved, non-Published version. It creates a new version and marks the old one superseded (migration `0004_response_versioning`). `GET /response/responses/{id}/history` lists all versions, newest first.
- **Publish** goes through `MockGBPPublisher` only (**Mock**); nothing is sent to Google.
- Backend code: `api/services/response_jobs.py` (bulk Agent 4 jobs) and `api/services/response_actions.py` (approve, reject, edit, regenerate, publish, brand voice).

---

## Screenshots

| Step | Screenshot |
| --- | --- |
| Upload and format detection | [01-upload-detection.png](docs/screenshots/01-upload-detection.png) |
| Agent 3 results dashboard | [02-agent3-results.png](docs/screenshots/02-agent3-results.png) |
| Agent 3 Excel output | [03-agent3-excel-output.png](docs/screenshots/03-agent3-excel-output.png) |
| Agent 4 replies and human approval | [04-agent4-replies-approvals.png](docs/screenshots/04-agent4-replies-approvals.png) |
| Brand voice settings | [05-brand-voice.png](docs/screenshots/05-brand-voice.png) |
| Publish (**Mock**, no real Google call) | [06-mock-publish.png](docs/screenshots/06-mock-publish.png) |
| Agent 4 replies Excel output | [07-agent4-excel-output.png](docs/screenshots/07-agent4-excel-output.png) |
| Live upload progress (analysis, then replies) | [08-upload-live-progress.png](docs/screenshots/08-upload-live-progress.png) |
| Approval queue with counts and uniqueness scores | [09-approval-queue.png](docs/screenshots/09-approval-queue.png) |

See [docs/screenshots/README.md](docs/screenshots/README.md) for what each image shows.

---

## Folder Structure & Key Components

```text
ai-review-intelligence/
├── core/                         # Pure Python domain & AI logic (zero FastAPI/DB imports)
│   ├── config.py                 # Settings & get_settings() loaded from env / .env
│   ├── logging_config.py         # configure_logging() root formatter/level setup
│   ├── schemas/                  # Pydantic v2 contracts (Agent 3, Agent 4 response schemas, Excel rows)
│   ├── llm/                      # StructuredLLM, typed LLMError hierarchy, GeminiClient, FakeStructuredLLM (mock)
│   ├── embeddings/               # Embedder protocol, GeminiEmbedder, FakeEmbedder (mock), build_embedder()
│   ├── attributes/               # 5 PDF business categories (defaults.py), 25 aliases, AttributeCatalog
│   ├── reviews/                  # index_reviews_by_id() helper
│   ├── agents/review_intelligence/   # Agent 3: prompts/, nodes/, graph.py, runner.py, batch.py
│   ├── agents/response_generator/    # Agent 4: prompts/, nodes/, vector_store.py, uniqueness.py, approval.py,
│   │                                 # feedback.py, language.py, brand_config.py, pipeline.py, graph.py, runner.py, batch.py
│   ├── guardrails/               # Regex/keyword rules (EN/TA/HI + script check) & approval decisions
│   ├── gbp/                      # ReviewSource protocol & MockGBPReviewSource (mock)
│   ├── publishing/               # Publisher protocol & MockGBPPublisher (mock)
│   ├── validation/               # evidence.py (verbatim matcher) & scripts.py (Unicode script helpers)
│   ├── aggregation/              # attributes.py (importance/recurring) & not_mentioned.py (PDF A.6)
│   └── excel/                    # reader.py, sheets.py, writer.py (Agent 3), response_writer.py (Agent 4)
├── api/                          # Thin FastAPI layer + PostgreSQL persistence
│   ├── main.py                   # create_app(), lifespan(), /health, ProgrammingError migration 503 handler
│   ├── dependencies.py           # get_db, get_graph, get_response_runtime, get_review_source, get_settings
│   ├── schemas.py                # API DTOs for Agent 3, Agent 4, Mock GBP import, Brands, Health
│   ├── routers/                  # review_intelligence.py (+ hidden /agent3 alias), brands.py, response.py
│   ├── services/                 # review_intelligence_jobs.py, review_intelligence_uploads.py, brands.py, responses.py
│   └── db/                       # session.py, models.py, mappers.py, schema_check.py, *_repository.py
├── web/                          # React 19 + TypeScript + Vite + Tailwind v4 dashboard
│   ├── openapi.json              # Exported FastAPI OpenAPI schema
│   └── src/
│       ├── app/                  # Router, AppLayout, HealthBadge, ThemeToggle, ThemeProvider, providers
│       ├── features/             # upload/, jobs/, results/, brands/, approvals/ (Approval Queue + Publishing History)
│       └── shared/               # Axios client, error normalizer, schema.d.ts, reviewIntelligence.ts, responses.ts, UI primitives
├── migrations/                   # Alembic config & 0001_initial_schema.py, 0002_agent4_responses.py, 0003_idempotent_reviews.py
├── scripts/                      # sample builders, run_review_intelligence_excel.py, run_response_excel.py, export_openapi.py, postgres-init/
├── data/
│   ├── samples/                  # agent3_sample_input.xlsx, spice_garden_ui_test.xlsx, response_sample_input.xlsx, brand_voices.json, mock_gbp_reviews.json
│   └── output/                   # Runtime CLI outputs (gitignored except .gitkeep)
├── tests/
│   ├── unit/                     # Offline unit tests using fakes/in-memory Qdrant (default pytest run)
│   └── integration/              # PostgreSQL/API tests (@pytest.mark.db) & live Gemini tests (@pytest.mark.live)
└── docs/                         # ProManage mapping, tech stack, architecture, coverage, demos, explanations/, implementation/
```

---

## Fake vs. Real Gemini Mode

### `LLM_MODE=fake` & `RESPONSE_EMBEDDING_PROVIDER=fake` (Mock Mode — Development & UI Testing)
- **What it does**: `FakeStructuredLLM` (`core/llm/fake_client.py`) and `FakeEmbedder` (`core/embeddings/fake_embedder.py`) swap real Gemini calls for deterministic offline outputs, logging `WARNING: LLM_MODE=fake: results are mock`.
- **How it works**:
  - **Agent 3 mock**: Splits the `<review>` text into clauses, matches English/Tamil/Hindi keywords and star-rating fallbacks, emits attributes present in the prompt's catalog, and copies matched clauses as verbatim `evidence`.
  - **Agent 4 mock**: `FakeStructuredLLM` picks from 64 hash-selected English reply combinations (`sha256(prompt)`), skipping drafts already quoted in the prompt on retries; `LLMJudgeResult` always returns `passed=True` (`MOCK_JUDGE_RESULT`); and `FakeEmbedder` computes `sha256`-hashed bag-of-words L2 vectors. Regex guardrails and script checks still enforce normally.
- **Important caveats**:
  - Makes **zero** network calls and consumes **zero** Gemini quota (no `GEMINI_API_KEY` needed).
  - **Does NOT represent real Gemini reasoning, Tamil generation quality, or semantic similarity.**
  - Note: `scripts/run_response_excel.py` obeys `LLM_MODE` and `RESPONSE_EMBEDDING_PROVIDER`, whereas standalone `scripts/run_review_intelligence_excel.py` always constructs `GeminiClient`.

### `LLM_MODE=gemini` (Real Gemini Mode)
- **Configuration**: Set `LLM_MODE=gemini`, `RESPONSE_EMBEDDING_PROVIDER=gemini`, a valid `GEMINI_API_KEY`, and `GEMINI_MODEL` in `.env` (`.env.example` defaults to `gemini-3.8-flash`, which hit instant HTTP `429 RESOURCE_EXHAUSTED` quota errors on test keys; `gemini-3.5-flash-lite` + `gemini-embedding-2` succeeded on a 7-review live run on 2026-12-08).
- **How to run real Gemini requests**:
  - **Agent 3 CLI**: `.venv/bin/python scripts/run_review_intelligence_excel.py data/samples/agent3_sample_input.xlsx data/output/agent3_output.xlsx`
  - **Agent 3 -> 4 CLI (quota-safe)**: `GEMINI_MODEL=gemini-3.5-flash-lite GEMINI_MAX_RETRIES=0 RESPONSE_CONCURRENCY=1 REVIEW_INTELLIGENCE_CONCURRENCY=1 RESPONSE_QDRANT_PATH=:memory: .venv/bin/python scripts/run_response_excel.py data/samples/response_sample_input.xlsx data/output/response_live.xlsx --brand-config data/samples/brand_voices.json --limit 2`
  - **FastAPI + UI**: Start `uvicorn api.main:app --reload` with `LLM_MODE=gemini` and run analyses + approvals via the React UI.
  - **Live pytest suite**: `.venv/bin/pytest -m live -q` (`13` tests; requires real `GEMINI_API_KEY`).
- **Honest verification note**: In this documentation audit pass, all offline backend checks (`pytest -q`: `798 passed, 44 deselected`), DB integration tests (`pytest -m db`: `31 passed`) and frontend checks (`npm test`: `32` files / `168 passed`) ran against fakes/mocks on 2026-12-09. Live Gemini tests (`@pytest.mark.live`, `13` collected) were not re-executed here; default `gemini-3.8-flash` remains `Not live-tested`. See [COMPLIANCE_AUDIT.md](docs/implementation/COMPLIANCE_AUDIT.md) for the recorded 2026-12-08 `gemini-3.5-flash-lite` 7-review run.

---

## Environment Configuration

Copy `.env.example` to `.env` at the repository root:

| Variable | Default (`.env.example`) | Purpose |
|---|---|---|
| `LLM_MODE` | `gemini` | `gemini` for real Gemini API calls; `fake` for deterministic mock responses in FastAPI |
| `GEMINI_API_KEY` | `your-gemini-api-key-here` | Google Gemini API key (keep secret in `.env`; never commit) |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model ID passed to `google-genai` |
| `GEMINI_MAX_RETRIES` | `3` | Retry attempts on transient `429`, `5xx`, timeout, or network errors |
| `GEMINI_TIMEOUT_SECONDS` | `60` | Per-request timeout in seconds |
| `GEMINI_RETRY_BASE_DELAY` / `GEMINI_RETRY_MAX_DELAY` | `1.0` / `20.0` | Exponential backoff bounds in seconds |
| `GEMINI_PARSE_RETRIES` | `1` | Retries when Gemini returns empty or invalid JSON/schema output |
| `EVIDENCE_CORRECTION_RETRIES` | `1` | Bounded Node 2 retries for ungrounded attribute evidence quotes |
| `REVIEW_INTELLIGENCE_CONCURRENCY` | `2` | Max concurrent reviews processed in `run_agent3_batch` (legacy `AGENT3_CONCURRENCY` is still read as a fallback; the new name wins if both are set) |
| `REVIEW_INTELLIGENCE_SUPPORTED_LANGUAGES` | `English, Tamil, Hindi` | "Supported Language" input passed to both Agent 3 prompts (output fields stay English) |
| `RESPONSE_SIMILARITY_THRESHOLD` | `0.85` | Max cosine similarity (`0..1`) before Agent 4 regenerates (overridable per brand in `BrandVoice`) |
| `RESPONSE_MAX_ATTEMPTS` | `3` | Max generation attempts per review (`1` initial + `2` retries) |
| `RESPONSE_AUTO_APPROVE_POSITIVE` | `false` | Global default for auto-approving clean Positive replies (`false` keeps human approval visible) |
| `RESPONSE_LLM_JUDGE_ENABLED` | `true` | Enables optional LLM guardrail judge (judge still runs on non-English replies) |
| `RESPONSE_CONCURRENCY` | `2` | Max concurrent brand groups in `run_response_batch` (same-brand reviews stay sequential) |
| `RESPONSE_GENERATION_TEMPERATURE` | `0.7` | Generation temperature for varied phrasing |
| `RESPONSE_EXAMPLES_TOP_K` | `3` | Number of previous/approved brand replies retrieved per review context |
| `RESPONSE_EMBEDDING_PROVIDER` | `gemini` | `gemini` for `GeminiEmbedder`; `fake` for `FakeEmbedder` (Mock) |
| `RESPONSE_EMBEDDING_MODEL` / `_DIMENSIONS` | `gemini-embedding-2` / `768` | Embedding model and Qdrant collection vector dimensions |
| `RESPONSE_QDRANT_PATH` | `data/qdrant` | Local persistent Qdrant storage directory (`:memory:` in unit tests/ephemeral CLI) |
| `RESPONSE_QDRANT_URL` | *(empty)* | Optional external Qdrant server URL (used instead of `RESPONSE_QDRANT_PATH` when set) |
| `RESPONSE_QDRANT_COLLECTION` | `responses` | Qdrant collection name for reply vectors |
| `RESPONSE_GBP_MOCK_FILE` | `data/samples/mock_gbp_reviews.json` | JSON file behind the Mock GBP review source |
| `RECURRING_MIN_MENTIONS` | `2` | Minimum per-sentiment mentions to appear in `recurring_positive` / `recurring_negative` |
| `DATABASE_URL` | `postgresql+psycopg://postgres:postgres@localhost:5432/gbp_review_intelligence` | Primary PostgreSQL connection URL for FastAPI and Alembic |
| `TEST_DATABASE_URL` | `postgresql+psycopg://postgres:postgres@localhost:5432/gbp_review_intelligence_test` | Dedicated PostgreSQL database URL used by `pytest -m db` |
| `LOG_LEVEL` | `INFO` | Root Python log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

Optional frontend config (`web/.env.example`): `VITE_API_BASE_URL=/api` (used by Vite dev proxy to forward `/api/*` to `http://localhost:8000`); "Try with sample data" on the Upload page fetches the sample workbook from `GET /response/template` (backed by `data/samples/response_sample_input.xlsx`) and starts a job with `demo=true`: that job and its replies run on simulated AI (fake LLM + fake embeddings, no Gemini calls, labelled "Demo data: simulated AI results, no live model"); normal uploads use the configured model. `VITE_SHOW_API_STATUS=true` shows the green "API ok" header badge for demos (default off: the header only shows a "Service unavailable/degraded" indicator with retry when the API or database is down).

---

## Fresh-Clone Setup & Startup

### 1. Python Backend Environment (Python 3.11+)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env
# Edit .env: set LLM_MODE=fake for mock UI testing, or LLM_MODE=gemini + GEMINI_API_KEY for real Gemini
```

### 2. PostgreSQL, Qdrant & Alembic Migrations
Choose **one** database option:

- **Option A — Docker Compose** (runs PostgreSQL `postgres:16-alpine` and creates both `gbp_review_intelligence` and `gbp_review_intelligence_test` via `scripts/postgres-init/01-create-test-db.sql`; note `docker-compose.yml` defines `postgres` only):
  ```bash
  docker compose up -d
  ```
- **Option B — Local PostgreSQL**:
  ```bash
  createdb gbp_review_intelligence
  createdb gbp_review_intelligence_test
  ```

Apply database migrations (`0001_initial_schema` + `0002_agent4_responses`):
```bash
.venv/bin/alembic upgrade head
```

**Qdrant Vector Store Modes**:
- **Local embedded folder (default)**: `RESPONSE_QDRANT_PATH=data/qdrant` persists vectors on disk with zero extra container. **One process at a time:** stop `uvicorn` before running CLI scripts against `data/qdrant`, or pass `RESPONSE_QDRANT_PATH=:memory:` for CLI runs.
- **External Qdrant server (optional)**: Run a Qdrant server and set `RESPONSE_QDRANT_URL=http://localhost:6333` in `.env` (server mode is `Not live-tested`).

### 3. CLI Sample Generation & Execution (Optional)
Sample workbooks are committed under `data/samples/`, or can be regenerated:
```bash
.venv/bin/python scripts/make_sample_input.py
.venv/bin/python scripts/make_ui_sample.py

# Requires LLM_MODE=gemini with valid GEMINI_API_KEY in .env:
.venv/bin/python scripts/run_review_intelligence_excel.py data/samples/agent3_sample_input.xlsx data/output/agent3_output.xlsx
```

Agent 4 (Agent 3 analysis + replies, one command). Sample input: `scripts/make_response_sample.py`.
```bash
# Fake mode (Mock LLM + Mock embeddings, no API key):
LLM_MODE=fake RESPONSE_EMBEDDING_PROVIDER=fake RESPONSE_QDRANT_PATH=:memory: \
  .venv/bin/python scripts/run_response_excel.py data/samples/response_sample_input.xlsx data/output/response_output.xlsx --brand-config data/samples/brand_voices.json

# Real Gemini (quota-safe: first 2 reviews only; passed once on gemini-3.5-flash-lite):
GEMINI_MAX_RETRIES=0 RESPONSE_CONCURRENCY=1 .venv/bin/python scripts/run_response_excel.py \
  data/samples/response_sample_input.xlsx data/output/response_live.xlsx --brand-config data/samples/brand_voices.json --limit 2
```

### 4. Start FastAPI Backend
```bash
.venv/bin/uvicorn api.main:app --reload
```
Interactive Swagger docs are served at `http://127.0.0.1:8000/docs`.

| Method | Path | Purpose | Status codes |
|---|---|---|---|
| `GET` | `/health` | Service and PostgreSQL (`SELECT 1`) health check | `200` |
| `POST` | `/review-intelligence/jobs/excel` | Upload `.xlsx` (max 5 MB), validate rows, start Agent 3 job | `202`, `400`, `413`, `415`, `422`, `503` |
| `POST` | `/review-intelligence/jobs` | Submit 1–500 JSON reviews, start Agent 3 job | `202`, `422`, `503` |
| `GET` | `/review-intelligence/jobs/{job_id}` | Poll job status and progress counters | `200`, `404`, `422` |
| `GET` | `/review-intelligence/jobs/{job_id}/results` | Fetch completed `JobResultsResponse` (`BatchAnalysisResponse` + `reviews` context) JSON | `200`, `404`, `409`, `422` |
| `GET` | `/review-intelligence/jobs/{job_id}/excel` | Download 2-sheet `review_intelligence_<job_id>.xlsx` report | `200`, `404`, `409`, `422` |
| `POST` | `/brands/{brand_name}/attributes` | Create a custom attribute for a brand and category | `201`, `409`, `422` |
| `GET` | `/brands/{brand_name}/attributes?category=` | List default and brand-specific custom attributes | `200`, `422` |

Agent 4 (`/response/`, GBP publishing is **Mock**):

| Method | Path | Purpose | Status codes |
|---|---|---|---|
| `POST` | `/response/jobs` | Generate replies for a completed review-intelligence job (`{"review_intelligence_job_id": ...}`), reusing its stored analysis; Approved, Published, Rejected and edited replies are never overwritten, and a job with nothing left to generate returns `200` as a no-op | `200`, `202`, `404`, `409`, `422`, `503` |
| `GET` | `/response/jobs/{job_id}` | Agent 4 job status | `200`, `404`, `422` |
| `GET` | `/response/jobs/{job_id}/results` | Responses with current approval/publishing state + counts | `200`, `404`, `409` |
| `GET` | `/response/jobs/{job_id}/excel` | PDF output workbook (`Review Responses` + `Review Notes`) | `200`, `404`, `409` |
| `GET` | `/response/responses?approval_status=Pending` | Approval queue (also `job_id`, `limit`, `offset`) | `200`, `422` |
| `GET` | `/response/responses/{id}` | One response | `200`, `404` |
| `POST` | `/response/responses/{id}/approve` | Pending → Approved | `200`, `404`, `409`, `503` |
| `POST` | `/response/responses/{id}/reject` | → Rejected (optional `{"reason": ...}`) | `200`, `404`, `409`, `503` |
| `PATCH` | `/response/responses/{id}` | Edit reply text (guardrails + uniqueness re-checked, back to Pending) | `200`, `404`, `409`, `422`, `503` |
| `POST` | `/response/responses/{id}/publish` | Mock GBP publish of an Approved reply | `200`, `404`, `409` |
| `GET` / `PUT` | `/response/brand-voices/{brand_name}` / `/response/brand-voices` | Read / save a brand voice | `200`, `404`, `422` |
| `GET` | `/response/gbp/locations` | Locations in the **Mock** GBP review source | `200`, `503` |
| `POST` | `/response/gbp/import` | Import reviews from the **Mock** GBP source and start the analysis job (`{"location_ids": [...]}`) | `202`, `404`, `422`, `503` |

If the database is behind the code, routes answer `503` with "Database schema is out of date … run `.venv/bin/alembic upgrade head`" (and the API logs a startup warning) instead of a bare `500`.

Legacy alias: every `/review-intelligence/jobs...` endpoint is also served at the old `/agent3/jobs...` path with identical behaviour. The alias is marked deprecated and hidden from OpenAPI/Swagger; new clients should use `/review-intelligence/...`.

### 5. Install & Start React Frontend (`web/`)
```bash
cd web
npm ci
# Optional: regenerate OpenAPI schema & TypeScript types when backend routes/schemas change (uses ../.venv/bin/python)
npm run gen:api
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://localhost:8000`.

**Frontend Pages**:
- `/` (`UploadPage`): unified drag-and-drop `.xlsx` upload (auto-detecting Agent 3 v2 exports vs raw reviews, with idempotent deduplication summary and optional auto-reply chaining), **How it works** 3-step guide + downloadable sample (`GET /response/template`), and progress tracking.
- `/results/:jobId` (`ResultsPage`): summary KPI cards, sentiment donut, top attributes stacked bar chart, recurring strengths/issues, searchable/filterable review table, `<mark>` evidence + `Not mentioned` drawer (`EvidenceDrawer`), `.xlsx` export, and primary **Generate replies** CTA.
- `/responses` (`ResponsesPage`): Agent 4 dashboard summary tiles, **Approval queue** (`Pending` / `Flagged` / `Approved` / `Rejected` / `All`), detail drawer (`Edit & approve`, `Approve`, `Reject`, `Publish (Mock)`), **Publishing history** tab with demo banner, and `responses_<job_id>.xlsx` export.
- `/brands` (`BrandSettingsPage`, nav **Brand Profile**): brand dropdown of existing brands plus **+ New brand** (opens on the most recent brand), indented category attribute tree, custom attribute creation, and a **Brand Voice** tab (tone and language dropdowns, guideline suggestions, vocabulary / avoid-phrase chips, Strict / Balanced / Relaxed similarity slider, auto-approve switch, static example reply). Brand voices can also be set via `PUT /response/brand-voices` or CLI JSON.

---

## Testing & Quality Checks

### Backend Checks (Latest Observed Offline Suite)
```bash
# 1. Offline suite (798 passed, 44 deselected: skips @pytest.mark.live and @pytest.mark.db via pyproject.toml)
.venv/bin/pytest -q

# 2. Static type checking & linting (111 source files clean)
.venv/bin/mypy core api
.venv/bin/ruff check .

# 3. PostgreSQL + FastAPI integration tests (31 passed; requires running PostgreSQL + TEST_DATABASE_URL)
TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/gbp_review_intelligence_test .venv/bin/pytest -m db -q

# 4. Live Gemini integration tests (13 collected; requires real GEMINI_API_KEY in .env; consumes API quota)
.venv/bin/pytest -m live -q
```

### Frontend Checks (Latest Observed Offline Suite)
```bash
cd web
npm run lint       # Passed
npm run typecheck  # Passed
npm run build      # Passed (vite production build; >500 kB Recharts chunk warning expected)
npm test           # Passed: 32 files, 168 tests
```

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| HTTP `503 "Database schema is out of date..."` | PostgreSQL missing `0001`/`0002`/`0003` tables or columns | Run `.venv/bin/alembic upgrade head` and restart `uvicorn` |
| Agent 4 startup logs `RuntimeError` & returns `503` | Two processes opened `RESPONSE_QDRANT_PATH=data/qdrant` | Stop the other process using `data/qdrant`, pass `RESPONSE_QDRANT_PATH=:memory:` for CLI runs, or use Qdrant server via `RESPONSE_QDRANT_URL` |
| `CollectionMismatchError` on startup/batch | `RESPONSE_EMBEDDING_DIMENSIONS` changed after creating Qdrant collection | Restore matching dimensions (`768` for `gemini-embedding-2`) or point `RESPONSE_QDRANT_COLLECTION` to a fresh collection |
| Instant HTTP `429 RESOURCE_EXHAUSTED` from Gemini | Test key lacks `gemini-3.8-flash` quota or exceeded 15 RPM | Set `GEMINI_MODEL=gemini-3.5-flash-lite`, reduce concurrency to `1`, use `--limit 2`, or switch to `LLM_MODE=fake` |
| Frontend Vitest `TestTimeoutError` when run alongside pytest | CPU saturation spawning 26 parallel `jsdom` workers | Re-run `cd web && npm test` standalone (without parallel backend test suites) |

---

## Implementation Status

| Component | Status | Verification & Notes |
|---|---|---|
| Project skeleton & config | Implemented | Folder layout, Pydantic settings (`core/config.py`), logging, pytest/mypy/ruff setup |
| Pydantic schemas | Implemented | Input, attributes, Node 1/Node 2 JSON outputs, batch, Excel Sheet 1 & Sheet 2 rows; unit-tested |
| Attribute catalog | Implemented | In-memory defaults for 5 categories, 25 aliases, per-brand custom hierarchy; unit-tested |
| Gemini client | Implemented | Mocked unit tests pass; prior live runs passed on `gemini-3.5-flash-lite` (intermittent HTTP 503/429 observed); default `gemini-3.8-flash` `Not live-tested` |
| Node 1 (Review-level) | Implemented | Unit-tested with fake LLM; prior Flash-Lite live tests passed for sarcasm and Tamil-to-English; default `gemini-3.8-flash` `Not live-tested` |
| Node 2 (Attribute-level) | Implemented | Unit-tested with fake LLM; prior Flash-Lite extraction passed; default `gemini-3.8-flash` `Not live-tested` |
| Evidence validator | Implemented | Deterministic normalized substring check + bounded retry wired into LangGraph (`evidence_check`); unit-tested + verified in 7-review Flash-Lite run |
| LangGraph flow, batch & A.6 | Implemented | Single-review 3-node graph, bounded-concurrency batch runner, importance aggregation, `not_mentioned_by_review` (PDF A.6); unit-tested + 7-review Flash-Lite live run (`gemini-3.8-flash` `Not live-tested`) |
| Excel I/O & CLI | Implemented | Reader, formula-safe 2-sheet writer, sample generators, `run_review_intelligence_excel.py` CLI; unit-tested (`gemini-3.8-flash` `Not live-tested`) |
| PostgreSQL + migrations | Implemented | Sync SQLAlchemy 2.x models/mappers/repositories (`api/db/`), Alembic `0001_initial_schema.py` + `0002_agent4_responses.py`, startup schema check; mapper unit + DB integration tests (`20` `@pytest.mark.db` tests collected) |
| FastAPI endpoints | Implemented | Excel/JSON jobs, polling, results, Excel download, brand attributes, `/health`; validation unit + PostgreSQL/API integration tests |
| Fake LLM mode (`LLM_MODE=fake`) | Mock (dev/UI testing only) | Deterministic keyword/star heuristics for Agent 3 + hash-picked mock replies & always-pass judge for Agent 4 (`core/llm/fake_client.py`); sample workbooks in `data/samples/` |
| React dashboard (`web/`) | Implemented (`Not live-tested` with live Gemini) | App shell, theme tokens, upload & polling, results charts, review table & evidence drawer (`Not mentioned` + `<mark>`), approvals & publishing history, brand settings; ESLint, `tsc`, Vite build, and Vitest (`26` files, `106` passed) pass; browser-checked once in fake mode |
| Agent 4 schemas & `RESPONSE_*` config | Implemented | `core/schemas/response.py`, `core/config.py`; unit-tested |
| Agent 4 embedder + Qdrant store | Implemented | `GeminiEmbedder` (live test `test_response_embedder_live.py` passed once on `gemini-embedding-2`, 768 dims); `ResponseVectorStore` tested on Qdrant `:memory:` and local file mode; server mode `Not live-tested` |
| `FakeEmbedder` (`RESPONSE_EMBEDDING_PROVIDER=fake`) | Mock (dev/tests only) | Hashed bag-of-words, not semantic |
| Agent 4 uniqueness engine | Implemented | Brand/store/batch similarity, generic phrases, regeneration feedback, best-attempt pick; unit-tested with `FakeEmbedder` + Qdrant `:memory:` |
| Agent 4 guardrail rules | Implemented | `core/guardrails/rules.py`: review-side + reply-side regex/keyword checks (English-first, plus Tamil/Hindi refund and commitment patterns), Tamil soft commitments, mixed-script check (`Unexpected Script`); outcome + approval decision; unit-tested; Tamil/script fix live-validated once on `gemini-3.5-flash-lite` (4 calls, 4 passed); soft-commitment rule `Not live-tested` |
| Agent 4 LLM guardrail judge | Implemented | `nodes/guardrail_judge.py`; unit-tested with a fake `StructuredLLM`; live test `test_guardrail_judge_live.py` passed once on `gemini-3.5-flash-lite` (2 calls; flagged the refund promise); Step 6 drops review-only Legal/Medical/Financial judge findings; Tamil judge tests passed once live (flagged a Tamil commitment, passed a safe Tamil apology); default `gemini-3.8-flash` `Not live-tested`; judge failure routes to human approval |
| Agent 4 context node | Implemented | `nodes/context.py` + `language.py`: Agent 3 fields, refund hint, review findings, advisory language hint, brand history/approved examples from Qdrant; unit-tested with `FakeEmbedder` + Qdrant `:memory:` |
| Fake guardrail judge (`LLM_MODE=fake`) | Mock | `FakeStructuredLLM` returns `LLMJudgeResult(passed=True)`; regex guardrails still apply |
| Agent 4 generation node | Implemented | `prompts/reply_generation.py` (PDF §D sections) + `nodes/generate_reply.py` + `feedback.py`; unit-tested with fake LLMs; live test `test_reply_generation_live.py` passed once on `gemini-3.5-flash-lite` (2 calls; Tamil reply contained one Bengali-script word and an improvement commitment); default `gemini-3.8-flash` `Not live-tested` |
| Fake reply generation (`LLM_MODE=fake`) | Mock | Hash-picked English sentences; regeneration always returns a different reply |
| Agent 4 graph + bulk runner | Implemented | `graph.py` (context → generate → evaluate → regenerate/finalize), `runner.py`, `batch.py` (one review-embedding call, same-brand sequential, brands concurrent), `dependencies.py`; unit-tested + fake pipeline test pass; 7-review live CLI run passed on `gemini-3.5-flash-lite` (default `gemini-3.8-flash` `Not live-tested`) |
| Agent 4 Excel output + CLI | Implemented | `core/excel/response_writer.py` (exact 11 PDF columns + extra `Review Notes` sheet), `brand_config.py`, `pipeline.py` (Agent 3 → Agent 4), `scripts/run_response_excel.py`; fake-mode tested; 2-review and 7-review live CLI runs passed on `gemini-3.5-flash-lite` + `gemini-embedding-2`; full 12-review live batch `Not live-tested` |
| Agent 4 approval workflow | Implemented | `approval.py`: approve / reject / edit (rules + uniqueness re-checked) / publish transitions, Qdrant status sync incl. auto-approved replies; unit-tested with `FakeEmbedder` + Qdrant `:memory:` |
| Agent 4 PostgreSQL (`responses`, `brand_voices`) | Implemented | Alembic `0002_agent4_responses.py`, `api/db/response_repository.py`; DB integration tests pass on local PostgreSQL |
| GBP review import | Mock | `core/gbp/review_source.py` + `data/samples/mock_gbp_reviews.json`; no Google call; real adapter Pending |
| GBP publishing | Mock | `core/publishing/mock_publisher.py`; nothing is posted to Google; blank GBP Location ID fails |
| Agent 4 API (`/response/`) | Implemented | `api/routers/response.py`, `api/services/response_jobs.py`, `api/services/response_actions.py`; route unit tests + end-to-end API test on PostgreSQL (fake LLM + fake embeddings); real Gemini via API `Not live-tested` |
| Agent 4 approval UI (`web/`) | Implemented | `features/approvals/`: Generate replies from results, dashboard tiles, approval queue (Pending/Flagged/Approved/Rejected), detail drawer, approve / edit & re-check / reject / regenerate (new version, history kept) / publish (Mock); Vitest + lint + typecheck + build pass; browser-checked once in fake mode; real Gemini via UI `Not live-tested` |

## Known Limitations

- **Gemini quota & untested default `gemini-3.8-flash`**: Default `gemini-3.8-flash` hit instant HTTP `429 RESOURCE_EXHAUSTED` quota limits on test keys (`Not live-tested`); live runs verified `gemini-3.5-flash-lite` (`15 RPM`) + `gemini-embedding-2` up to 7 reviews, alongside occasional provider HTTP `503` responses.
- **No authentication / RBAC**: FastAPI routes expose no auth layer and are intended for local or trusted internal callers only (`GEMINI_API_KEY` and `DATABASE_URL` remain server-side in `.env`).
- **`BackgroundTasks` is not a durable queue**: Jobs execute in-process via FastAPI `BackgroundTasks`; restarting the API server interrupts any `running` job (production scale requires Redis + ARQ/Celery).
- **Mock GBP integration & Brand Voice UI**: GBP review import (`MockGBPReviewSource`) and publishing (`MockGBPPublisher`) are Mock (real GBP OAuth/API Pending); `/brands` edits custom attributes only while Brand Voices are configured via `PUT /response/brand-voices` or CLI JSON; Qdrant server mode (`RESPONSE_QDRANT_URL`) is `Not live-tested`.
- **Global `review_id` uniqueness**: `reviews.review_id` is the primary key across brands and stores, assuming review IDs do not collide across tenants.
- **Frequency-based `Attribute Importance`**: Computed as `mention_count / successful_reviews_of_business` (bounded in `[0, 1]`, without sentiment weighting).
- **Confidence scores tend to be high**: Gemini frequently outputs high confidence values (`0.95–1.0` observed in prior sample output), so confidence should not be relied on without deterministic evidence validation.

## Documentation

Start with the **[documentation index](docs/README.md)**: it says which document to read for each question.

- **Development standards & Frontend guide**: [AGENTS.md](AGENTS.md) · [web/README.md](web/README.md)
- **Implementation documentation (`docs/implementation/`)**:
  - [Implementation Index](docs/implementation/README.md)
  - [Agent 3 Step Docs (Steps 1–6)](docs/implementation/agent3/STEP_01_SCHEMAS_CONFIG_INGESTION.md)
  - [Agent 4 Step Docs (Steps 1–12 & Frontend F0–F5)](docs/implementation/agent4/STEP_01_SCHEMAS_CONFIG.md) · [Step 12 — Unified Upload](docs/implementation/agent4/STEP_12_AGENT4_EXCEL_UPLOAD.md)
  - [ProManage PDF Compliance Audit](docs/implementation/COMPLIANCE_AUDIT.md)
- **Requirements coverage & demos**:
  - [Agent 3 Requirements Coverage](docs/review-intelligence-requirements-coverage.md)
  - [Agent 4 Requirements Coverage](docs/response-requirements-coverage.md)
  - [5-Minute Agent 3 Demo Script](docs/demo-review-intelligence.md)
  - [5-Minute Agent 4 End-to-End Demo Script](docs/demo-response-intelligence.md)
  - [Frontend Manual Demo Checklist](docs/frontend-demo-checklist.md)
- **Research, stack & architecture**:
  - [ProManage Research & Requirement Mapping](docs/01-promanage-research-mapping.md)
  - [Tech Stack Decisions](docs/02-tech-stack.md)
  - [Architecture & Actual Implementation Notes](docs/03-architecture.md)
- **Concept & step walkthroughs (`docs/explanations/`)**:
  - [01 — Big Picture](docs/explanations/01-big-picture.md) · [02 — Agent 3 Flow](docs/explanations/02-agent3-flow.md) · [03 — Agent 4 Flow](docs/explanations/03-agent4-flow.md) · [04 — Guardrails & Approval](docs/explanations/04-guardrails-approval.md) · [05 — DB, API & Folders](docs/explanations/05-data-api-folders.md)
  - Agent 3 internals: [08 — Evidence Validator](docs/explanations/08-evidence-validator.md) · [09 — Agent 3 Graph](docs/explanations/09-agent3-graph.md) · [10 — Batch & Aggregation](docs/explanations/10-batch-aggregation.md) · [11 — Excel I/O](docs/explanations/11-excel.md) · [12 — Database](docs/explanations/12-database.md) · [13 — FastAPI](docs/explanations/13-api.md) · [14 — Fake Mode](docs/explanations/14-fake-llm-mode.md)
  - Agent 4 internals: [15 — Schemas & Config](docs/explanations/15-response-schemas-config.md) · [16 — Embedder & Qdrant](docs/explanations/16-response-embedder-qdrant.md) · [17 — Uniqueness](docs/explanations/17-response-uniqueness.md) · [18 — Guardrails](docs/explanations/18-response-guardrails.md) · [19 — Context](docs/explanations/19-response-context.md) · [20 — Generation](docs/explanations/20-response-generation.md) · [21 — Graph & Runner](docs/explanations/21-response-graph-runner.md) · [22 — Excel & CLI](docs/explanations/22-response-excel-cli.md) · [23 — Approval, DB & API](docs/explanations/23-response-approval-api.md) · [24 — Unified Upload & Idempotency](docs/explanations/24-unified-upload-and-idempotency.md)
  - Frontend: [F3 — App Shell](docs/explanations/frontend-03-app-shell.md) · [F4 — Upload & Polling](docs/explanations/frontend-04-upload-polling.md) · [F4.5 — Theme](docs/explanations/frontend-045-theme.md) · [F5 — Results Overview](docs/explanations/frontend-05-results-overview.md) · [F6 — Table & Evidence](docs/explanations/frontend-06-table-evidence.md) · [F7 — Brand Settings](docs/explanations/frontend-07-brand-settings.md) · [F8 — Approvals UI](docs/explanations/frontend-08-approvals-ui.md)
