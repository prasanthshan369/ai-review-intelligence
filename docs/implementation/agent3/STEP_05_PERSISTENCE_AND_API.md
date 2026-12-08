# Agent 3 — Step 5: PostgreSQL Persistence & FastAPI

**Status:**
- Alembic `0001_initial_schema`, ORM models/mappers, repositories, upload/job/brand services, `/health`, `/review-intelligence/...`, `/brands/...`, deprecated hidden `/agent3/...` alias, and outdated-schema `503` handler: **Implemented**.
- Offline route/validation/mapper unit tests pass in `pytest -q`; PostgreSQL DB + API integration tests (`10` Agent 3 tests inside `20` `@pytest.mark.db` tests) pass against local PostgreSQL with deterministic fake LLMs (not re-run in this documentation audit).

Concepts and request diagrams live in [docs/explanations/12-database.md](../../explanations/12-database.md) and [docs/explanations/13-api.md](../../explanations/13-api.md). This document covers implementation contracts.

---

## 1. Purpose and Responsibilities

Expose Agent 3 and custom brand attribute management over REST APIs backed by PostgreSQL while keeping `core/` strictly framework- and database-free:
- Persist brands, stores, brand custom attributes, jobs, reviews, review analyses, and attribute sentiments cleanly in PostgreSQL (`0001_initial_schema`).
- Bound Excel uploads cleanly (`5 MB`, `.xlsx` only, temp-file path redaction), validate JSON batches (`1..500`), and execute `run_agent3_batch` in FastAPI `BackgroundTasks`.
- Commit the pending job and upserted reviews *before* scheduling background execution, and save final results + job completion inside one atomic transaction.
- Reconstruct completed `JobResultsResponse` JSON (including `not_mentioned_attributes`) and `.xlsx` reports straight from PostgreSQL without re-calling Gemini.
- Surface clear `503` guidance at runtime if Alembic migrations have not been applied (`api/db/schema_check.py`).

---

## 2. Architecture and Folders

```text
migrations/versions/
  0001_initial_schema.py              brands, jobs, stores, brand_attributes, reviews,
                                      review_analyses, attribute_sentiments
api/
  main.py                             create_app(), lifespan(), /health, ProgrammingError 503 handler
  dependencies.py                     get_db, get_graph, get_base_catalog, get_settings
  schemas.py                          JobCreated, JobStatusResponse, AttributeCreate,
                                      BrandAttributeItem, ReviewContext, JobResultsResponse, HealthResponse
  routers/
    review_intelligence.py            _routes -> router (/review-intelligence) + legacy_router (/agent3)
    brands.py                         /brands/{brand_name}/attributes
  services/
    review_intelligence_uploads.py    MAX_EXCEL_BYTES (5 MB), bounded read, parse_uploaded_excel()
    review_intelligence_jobs.py       start_job(), enqueue_agent3_job(), run_job(),
                                      get_completed_job_results(), get_completed_job_excel()
    brands.py                         create_brand_custom_attribute(), list_brand_attributes_for_brand()
  db/
    session.py, models.py, mappers.py, schema_check.py
    job_repository.py, review_repository.py, catalog_repository.py, agent3_repository.py, repositories.py
```

---

## 3. PostgreSQL Tables (`0001_initial_schema`)

| Table | Key Columns / Constraints | Role |
|---|---|---|
| `brands` | `id` PK, `name` unique (`String(255)`) | Top-level customer brand |
| `stores` | `id` PK, `brand_id` FK (`brands`), `(brand_id, business_name)` unique, `business_category`, `gbp_location_id` | Store location metadata |
| `brand_attributes` | `id` PK, `brand_id` FK, `attribute_id`, `name`, `category`, `parent_id`, unique `(brand_id, category, attribute_id)` | Brand-configured custom attributes |
| `jobs` | `id` UUID PK, `type` (`"agent3"` frozen for Agent 3), `status` check (`pending`/`running`/`completed`/`failed`), `total`, `succeeded`, `failed`, `input_filename`, `error`, `finished_at` | Batch execution tracking |
| `reviews` | `review_id` Text PK, `store_id` FK, `review_text`, `star_rating`, `reviewer_name`, `review_date`, `business_description` | Normalized review store shared with Agent 4 |
| `review_analyses` | `review_id` PK+FK, `job_id` FK (`SET NULL`), `status`, `error`, `overall_sentiment`, `overall_confidence`, JSONB topic/aspect/complaint/issue lists, `processed_at` | Agent 3 Sheet 1 state |
| `attribute_sentiments` | `id` PK, `review_id` FK, `attribute_id`, `attribute`, `parent_attribute`, `attribute_category`, `sentiment`, `confidence`, `customer_feedback`, `evidence`, `recommended_improvement_area`, `is_new`, `importance` | Agent 3 Sheet 2 state |

---

## 4. API Surface & Status Codes

| Endpoint | Success | Errors | Notes |
|---|---|---|---|
| `GET /health` | `200` (`database: "ok" \| "error"`) | — | Runs `SELECT 1` via threadpool |
| `POST /review-intelligence/jobs/excel` | `202 JobCreated` | `400`, `413` (>5 MB), `415` (non-`.xlsx`), `422` (0 valid rows), `503` | Commits pending `Job` before background task |
| `POST /review-intelligence/jobs` | `202 JobCreated` | `422` (<1, >500, or duplicate `review_id`), `503` | JSON batch input |
| `GET /review-intelligence/jobs/{job_id}` | `200 JobStatusResponse` | `404`, `422` | Polled every 2s by UI |
| `GET /review-intelligence/jobs/{job_id}/results` | `200 JobResultsResponse` | `404`, `409` (not completed), `422` | Includes `reviews` context + `not_mentioned_attributes` |
| `GET /review-intelligence/jobs/{job_id}/excel` | `200` `.xlsx` stream | `404`, `409` (not completed), `422` | `Content-Disposition: attachment; filename="review_intelligence_<job_id>.xlsx"` |
| `POST /brands/{brand_name}/attributes` | `201 AttributeDefinition` | `409` (duplicate), `422` (cycle / missing parent / invalid name) | Validated via `AttributeCatalog` before DB write |
| `GET /brands/{brand_name}/attributes?category=` | `200 list[BrandAttributeItem]` | `422` | Merges defaults + brand customs with `is_custom` flag |

Frozen compatibility contracts (never renamed):
- Persisted `jobs.type = "agent3"`
- Hidden deprecated alias `/agent3/...` mounted alongside `/review-intelligence/...` (`include_in_schema=False`)

---

## 5. Verification & Tests

Offline tests collected and passing in `pytest -q`:
- `tests/unit/test_db_mappers.py` (3 tests): round-trip ORM <-> Pydantic mapping and reconstruction.
- `tests/unit/test_api_validation.py` (9 tests): upload bounds, 413/415/400/422 errors, JSON bounds, brand field checks.
- `tests/unit/test_brands_service.py` (3 tests) & `tests/unit/test_brands_api.py` (2 tests): `is_custom` tagging, 409/422 mapping.
- `tests/unit/test_review_intelligence_uploads.py` (3 tests): 64 KB chunk cap, temp path redaction, duplicate IDs.
- `tests/unit/test_review_intelligence_jobs_service.py` (7 tests): early commit order, transaction atomicity, `fail_job`, `not_mentioned_attributes`, 409 incomplete check.
- `tests/unit/test_review_intelligence_routes.py` (11 tests): OpenAPI contract, hidden `/agent3` parity, 503 missing key.

PostgreSQL DB integration tests (`@pytest.mark.db`, not run in default offline suite):
- `tests/integration/test_db_repositories.py` (5 tests) & `tests/integration/test_api_agent3.py` (5 tests).

---

## 6. Limitations

- FastAPI `BackgroundTasks` execute in-process; server restarts leave in-flight `running` jobs stranded until resubmitted.
- No authentication/RBAC layer (trusted local/internal environment only).
- Re-running an existing `review_id` replaces its prior `review_analyses` and `attribute_sentiments` rows atomically.

**Next step:** [Step 6 — Frontend Analysis UI](STEP_06_FRONTEND_ANALYSIS_UI.md)

