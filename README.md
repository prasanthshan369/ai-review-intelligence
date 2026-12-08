# GBP Review Intelligence

Review intelligence and auto-response system for Google Business Profile (GBP) reviews based on the ProManage GBP assessment.

- **Agent 3 (Review Intelligence)**: **Implemented** — two-level review & attribute sentiment analysis (LangGraph + Google Gemini structured JSON), deterministic verbatim evidence validation, batch importance aggregation, 2-sheet Excel import/export, PostgreSQL persistence, FastAPI endpoints, and a React + TypeScript dashboard.
- **Fake LLM Mode (`LLM_MODE=fake`)**: **Mock (dev/UI testing only)** — swaps Gemini for deterministic keyword/star-rating heuristics in `api/` so you can exercise the UI without API quota.
- **Agent 4 (Review Response Intelligence)**: **In progress** — schemas/config, Gemini embedder, Qdrant response store, uniqueness engine and guardrails are implemented; reply generation, approval queue and mock GBP publishing are **Pending**.

---

## Architecture & End-to-End Workflow

```mermaid
flowchart LR
  IN["Excel (.xlsx) / JSON API / React UI"] --> API["FastAPI (api/)"]
  CLI["CLI (scripts/run_review_intelligence_excel.py)"] --> BATCH["Agent 3 Batch Runner (core/)"]
  API --> BATCH
  BATCH --> GRAPH["LangGraph: Node 1 -> Node 2 -> Evidence Check"]
  GRAPH --> LLM["GeminiClient (real) or FakeStructuredLLM (mock)"]
  BATCH --> AGG["Attribute Importance & Recurring +/-"]
  API <--> PG[("PostgreSQL (brands, stores, reviews, jobs, analyses)")]
  API --> OUT["JSON Results + 2-Sheet Excel (.xlsx)"]
  CLI --> OUT
```

1. **Ingest & Validate**: Either the React UI (`/`), Swagger/API (`POST /review-intelligence/jobs/excel` or `POST /review-intelligence/jobs`), or CLI (`scripts/run_review_intelligence_excel.py`) accepts reviews. `core/excel/reader.py` validates headers, required fields, star ratings (`1–5`), ISO/Excel dates, and duplicate `review_id`s, returning valid `ReviewInput` rows plus per-row `RowError` entries.
2. **Create Pending Job (API path)**: `api/services/review_intelligence_jobs.py::start_job` upserts brands, stores, and reviews into PostgreSQL and commits a `pending` `Job` before returning `202 Accepted` with `job_id`, then schedules `run_job` via FastAPI `BackgroundTasks`.
3. **Run Agent 3 LangGraph (`core/agents/review_intelligence/`)**:
   - **Node 1 (`analyze_review`)**: Analyzes overall review sentiment, confidence, topics, positive/negative aspects, complaint categories, customer intent, and AI analysis (using star rating only as supporting context; writes English output even for Tamil/Hindi/mixed reviews).
   - **Node 2 (`analyze_attributes`)**: Loads category defaults plus brand-specific custom attributes from `AttributeCatalog`, extracts only mentioned attributes, and normalizes names/parents against the catalog.
   - **Node 3 (`validate_and_correct`)**: `core/validation/evidence.py::check_evidence` deterministically verifies every attribute's `evidence` quote is a verbatim normalized substring of the review; failing attributes get bounded correction retries (`EVIDENCE_CORRECTION_RETRIES`) and are dropped into `evidence_issues` if still ungrounded.
4. **Aggregate Batch Metrics (`core/aggregation/attributes.py`)**: `run_agent3_batch` processes reviews with bounded concurrency (`REVIEW_INTELLIGENCE_CONCURRENCY`), isolates single-row failures (`RowStatus.Failed`) without crashing the batch, computes per-business `AttributeImportance` (`mention_count / successful_reviews_of_business`), and extracts recurring positive/negative attributes (`RECURRING_MIN_MENTIONS`).
5. **Persist, Visualize & Export**: `save_agent3_results` + `finish_job` persist all outputs atomically in PostgreSQL. The frontend polls job status every 2s (currently via the legacy `GET /agent3/jobs/{job_id}` alias until `web/` migrates to `/review-intelligence/...`) and displays KPI cards, sentiment donut, top attributes stacked bars, recurring themes, searchable review table, highlighted evidence drawer, and `review_intelligence_<job_id>.xlsx` download (`Review Summary` + `Attribute-Level Sentiment` sheets via `write_agent3_excel`).

---

## Folder Structure & Key Components

```text
ai-review-intelligence/
├── core/                         # Pure Python domain & AI logic (zero FastAPI/DB imports)
│   ├── config.py                 # Settings & get_settings() loaded from env / .env
│   ├── logging_config.py         # configure_logging() root formatter/level setup
│   ├── schemas/                  # Pydantic v2 contracts (ReviewInput, ReviewAnalysis, AttributeSentiment, Agent3Output, BatchAnalysisResponse, Excel rows)
│   ├── llm/                      # StructuredLLM protocol, typed LLMError hierarchy, GeminiClient (retries/backoff), FakeStructuredLLM (mock)
│   ├── attributes/               # 5 PDF business categories (defaults.py), 25 aliases, and AttributeCatalog (brand overrides + cycle/parent validation)
│   ├── agents/review_intelligence/
│   │   ├── prompts/              # System & user prompts + <review> tag escaping (prompts only)
│   │   ├── nodes/                # analyze_review, analyze_attributes, validate_and_correct
│   │   ├── graph.py              # build_review_intelligence_graph() LangGraph compilation & safe error formatting
│   │   ├── runner.py             # run_agent3() single-review execution
│   │   └── batch.py              # run_agent3_batch() bounded-concurrency batch + aggregation
│   ├── validation/evidence.py    # normalize_for_match(), check_evidence(), check_all()
│   ├── aggregation/attributes.py # compute_attribute_importance(), find_recurring()
│   └── excel/                    # read_reviews_excel() & write_agent3_excel() (formula-safe 2-sheet export)
├── api/                          # Thin FastAPI layer + PostgreSQL persistence
│   ├── main.py                   # create_app(), lifespan startup, /health endpoint
│   ├── dependencies.py           # get_db, get_graph, get_base_catalog, get_settings
│   ├── schemas.py                # API DTOs (JobCreated, JobStatusResponse, JobResultsResponse, AttributeCreate, BrandAttributeItem, HealthResponse)
│   ├── routers/                  # review_intelligence.py (/review-intelligence/jobs...) & brands.py (/brands/{brand_name}/attributes)
│   ├── services/review_intelligence_jobs.py   # start_job(), run_job(), get_completed_job_results(), get_completed_job_excel()
│   └── db/                       # session.py (engine/session_scope), models.py (ORM), mappers.py, repositories.py
├── web/                          # React 19 + TypeScript + Vite + Tailwind v4 dashboard
│   ├── openapi.json              # Exported FastAPI OpenAPI schema (generated; gitignored)
│   └── src/
│       ├── app/                  # Router, AppLayout, HealthBadge, ThemeToggle, ThemeProvider, providers
│       ├── features/             # upload/, jobs/, results/, brands/ (feature components + TanStack Query hooks)
│       └── shared/               # Axios client, error normalizer, OpenAPI-generated types (schema.d.ts), UI primitives (Card, Button, Badge, ScrollArea, ErrorMessage)
├── migrations/                   # Alembic config (env.py) & 0001_initial_schema.py
├── scripts/                      # make_sample_input.py, make_ui_sample.py, run_review_intelligence_excel.py, export_openapi.py, postgres-init/
├── data/
│   ├── samples/                  # Committed sample input workbooks (agent3_sample_input.xlsx, spice_garden_ui_test.xlsx)
│   └── output/                   # Runtime CLI outputs (gitignored except .gitkeep)
├── tests/
│   ├── unit/                     # Offline unit tests using fakes/in-memory fixtures (default pytest run)
│   └── integration/              # PostgreSQL/API tests (@pytest.mark.db) & live Gemini tests (@pytest.mark.live)
└── docs/                         # ProManage mapping, tech stack, architecture, demo scripts, and step explanations
```

---

## Fake vs. Real Gemini Mode

### `LLM_MODE=fake` (Mock Mode — Development & UI Testing Only)
- **What it does**: `api/main.py` instantiates `FakeStructuredLLM` (`core/llm/fake_client.py`) instead of `GeminiClient` and logs `WARNING: LLM_MODE=fake: results are mock`.
- **How it works**: Splits the `<review>` text into clauses, matches English/Tamil/Hindi keywords and star-rating fallbacks, emits attributes only when present in the prompt's configured catalog, and copies the matched clause as verbatim `evidence`.
- **Important caveats**:
  - Makes **zero** network calls and consumes **zero** Gemini quota (no `GEMINI_API_KEY` required).
  - **Does NOT represent real Gemini quality, reasoning, sarcasm detection, or multilingual translation.** Use only for local development, API wiring, and UI verification.
  - Note: `scripts/run_review_intelligence_excel.py` always constructs `GeminiClient` (real Gemini mode) rather than reading `LLM_MODE=fake`.

### `LLM_MODE=gemini` (Real Gemini Mode)
- **Configuration**: Set `LLM_MODE=gemini`, a valid `GEMINI_API_KEY`, and `GEMINI_MODEL` (default `gemini-3.8-flash` in `.env.example`; free-tier `gemini-3.5-flash-lite` enforces ~15 RPM) in `.env`.
- **How to run real Gemini requests**:
  - **CLI**: `.venv/bin/python scripts/run_review_intelligence_excel.py data/samples/agent3_sample_input.xlsx data/output/agent3_output.xlsx`
  - **FastAPI + UI**: Start `uvicorn api.main:app --reload` with `LLM_MODE=gemini` and upload a workbook via `/` or `POST /review-intelligence/jobs/excel`.
  - **Live pytest suite**: `.venv/bin/pytest -m live -q` (requires a real `GEMINI_API_KEY`; skips automatically when missing/placeholder).
- **Honest verification note**: During this review, all backend unit checks, DB/API integration checks (`@pytest.mark.db`), and frontend checks ran against fake/mock LLMs; **live Gemini API tests (`@pytest.mark.live`) were NOT executed in this review**, and default `gemini-3.8-flash` remains `Not live-tested`. Earlier prior runs on `gemini-3.5-flash-lite` observed intermittent HTTP `503` and free-tier `429` rate limits.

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
| `RECURRING_MIN_MENTIONS` | `2` | Minimum per-sentiment mentions to appear in `recurring_positive` / `recurring_negative` |
| `DATABASE_URL` | `postgresql+psycopg://postgres:postgres@localhost:5432/gbp_review_intelligence` | Primary PostgreSQL connection URL for FastAPI and Alembic |
| `TEST_DATABASE_URL` | `postgresql+psycopg://postgres:postgres@localhost:5432/gbp_review_intelligence_test` | Dedicated PostgreSQL database URL used by `pytest -m db` |
| `LOG_LEVEL` | `INFO` | Root Python log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

Optional frontend config (`web/.env.example`): `VITE_API_BASE_URL=/api` (used by Vite dev proxy to forward `/api/*` to `http://localhost:8000`).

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

### 2. PostgreSQL & Alembic Migrations
Choose **one** database option:

- **Option A — Docker Compose** (creates both `gbp_review_intelligence` and `gbp_review_intelligence_test` automatically via `scripts/postgres-init/01-create-test-db.sql`):
  ```bash
  docker compose up -d
  ```
- **Option B — Local PostgreSQL**:
  ```bash
  createdb gbp_review_intelligence
  createdb gbp_review_intelligence_test
  ```

Apply database migrations:
```bash
.venv/bin/alembic upgrade head
```

### 3. CLI Sample Generation & Execution (Optional)
Sample workbooks are committed under `data/samples/`, or can be regenerated:
```bash
.venv/bin/python scripts/make_sample_input.py
.venv/bin/python scripts/make_ui_sample.py

# Requires LLM_MODE=gemini with valid GEMINI_API_KEY in .env:
.venv/bin/python scripts/run_review_intelligence_excel.py data/samples/agent3_sample_input.xlsx data/output/agent3_output.xlsx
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
- `/` (`UploadPage`): drag-and-drop `.xlsx` upload, transient accepted/skipped rows table, and `?job=<id>` status polling.
- `/results/:jobId` (`ResultsPage`): summary KPI cards, sentiment donut, top attributes stacked bar chart, recurring strengths/issues, searchable/filterable review table, `<mark>` evidence drawer, and `.xlsx` export.
- `/brands` (`BrandSettingsPage`): debounced brand selector, indented category attribute tree, and custom attribute creation.

---

## Testing & Quality Checks

### Backend Checks
```bash
# 1. Unit tests (default via pyproject.toml addopts: skips @pytest.mark.live and @pytest.mark.db)
.venv/bin/pytest -q

# 2. Static type checking & linting
.venv/bin/mypy core api
.venv/bin/ruff check .

# 3. PostgreSQL + FastAPI integration tests (requires running PostgreSQL + TEST_DATABASE_URL)
TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/gbp_review_intelligence_test .venv/bin/pytest -m db -q

# 4. Live Gemini integration tests (requires real GEMINI_API_KEY in .env; consumes API quota)
.venv/bin/pytest -m live -q
```

### Frontend Checks
```bash
cd web
npm run lint
npm run typecheck
npm run build
npm test
```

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
| Evidence validator | Implemented | Deterministic normalized substring check + bounded retry wired into LangGraph (`evidence_check`); unit-tested (`Not live-tested`) |
| LangGraph flow & batch | Implemented | Single-review 3-node graph + bounded-concurrency batch runner & importance aggregation; unit-tested (`Not live-tested`) |
| Excel I/O & CLI | Implemented | Reader, formula-safe 2-sheet writer, sample generators, `run_review_intelligence_excel.py` CLI; unit-tested (`Not live-tested` on current default model) |
| PostgreSQL + migrations | Implemented | Sync SQLAlchemy 2.x models/mappers/repositories (`api/db/`), Alembic `0001_initial_schema.py`; mapper unit + PostgreSQL DB integration tests pass |
| FastAPI endpoints | Implemented | Excel/JSON jobs, polling, results, Excel download, brand attributes, `/health`; validation unit + PostgreSQL/API integration tests pass (with fake LLM) |
| Fake LLM mode (`LLM_MODE=fake`) | Mock (dev/UI testing only) | Deterministic keyword/star heuristics in `core/llm/fake_client.py`; no Gemini calls; sample `data/samples/spice_garden_ui_test.xlsx` |
| React dashboard (`web/`) | Implemented (`Not live-tested`) | App shell, theme tokens, upload & polling, results charts, review table & evidence drawer, brand settings; ESLint, `tsc`, Vite build, and Vitest pass (`Not live-tested` in browser) |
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
| Agent 4 graph, approval workflow, publish | Pending | Steps 7–11 |

## Known Limitations

- **Free-tier Gemini quota & transient upstream errors**: Live Gemini batches share provider RPM limits (`15 RPM` observed on `gemini-3.5-flash-lite` as HTTP `429`) and occasional HTTP `503` responses.
- **No authentication / RBAC**: FastAPI routes expose no auth layer and are intended for local or trusted internal callers only (`GEMINI_API_KEY` and `DATABASE_URL` remain server-side in `.env`).
- **`BackgroundTasks` is not a durable queue**: Jobs execute in-process via FastAPI `BackgroundTasks`; restarting the API server interrupts any `running` job (production scale requires Redis + ARQ/Celery).
- **Global `review_id` uniqueness**: `reviews.review_id` is the primary key across brands and stores, assuming review IDs do not collide across tenants.
- **Frequency-based `Attribute Importance`**: Computed as `mention_count / successful_reviews_of_business` (bounded in `[0, 1]`, without sentiment weighting).
- **Confidence scores tend to be high**: Gemini frequently outputs high confidence values (`0.95–1.0` observed in prior sample output), so confidence should not be relied on without deterministic evidence validation.

## Documentation

- **Development standards**: [AGENTS.md](AGENTS.md)
- **Requirements coverage & demo**:
  - [Agent 3 Requirements Coverage](docs/review-intelligence-requirements-coverage.md)
  - [5-Minute Agent 3 Demo Script](docs/demo-review-intelligence.md)
  - [Frontend Manual Demo Checklist](docs/frontend-demo-checklist.md)
- **Research, stack & architecture**:
  - [ProManage Research & Requirement Mapping](docs/01-promanage-research-mapping.md)
  - [Tech Stack Decisions](docs/02-tech-stack.md)
  - [Architecture & Actual Implementation Notes](docs/03-architecture.md)
- **Step-by-step explanations (`docs/explanations/`)**:
  - [01 — Big Picture](docs/explanations/01-big-picture.md)
  - [02 — Agent 3 Flow](docs/explanations/02-agent3-flow.md)
  - [03 — Agent 4 Flow](docs/explanations/03-agent4-flow.md)
  - [04 — Guardrails & Approval](docs/explanations/04-guardrails-approval.md)
  - [05 — DB Tables, API & Folders](docs/explanations/05-data-api-folders.md)
  - [08 — Evidence Validator](docs/explanations/08-evidence-validator.md)
  - [09 — Agent 3 Graph](docs/explanations/09-agent3-graph.md)
  - [10 — Batch & Aggregation](docs/explanations/10-batch-aggregation.md)
  - [11 — Excel I/O](docs/explanations/11-excel.md)
  - [12 — Database Persistence](docs/explanations/12-database.md)
  - [13 — FastAPI Endpoints](docs/explanations/13-api.md)
  - [14 — Fake LLM Mode](docs/explanations/14-fake-llm-mode.md)
  - [Frontend 03–07 Walkthroughs](docs/explanations/frontend-03-app-shell.md)
