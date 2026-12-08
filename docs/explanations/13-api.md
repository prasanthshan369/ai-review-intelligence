# Part 13: FastAPI endpoints and background jobs

Date: 2026-12-07 (updated 2026-12-08). Status: **Implemented** for both **Review Sentiment & Attribute Intelligence Agent (Agent 3)** (`/review-intelligence/...`, `/brands/...`) and **Review Response Intelligence Agent (Agent 4)** (`/response/...`, see [23-response-approval-api.md](23-response-approval-api.md)), with validation unit tests and PostgreSQL API integration tests (`@pytest.mark.db`). Also served cleanly: `ProgrammingError` missing-schema checks return `503` hinting `.venv/bin/alembic upgrade head`.

## Request flow

```mermaid
sequenceDiagram
  participant Client
  participant Router as FastAPI Router
  participant Upload as review_intelligence_uploads
  participant Service as review_intelligence_jobs service
  participant DB as PostgreSQL
  participant Bg as BackgroundTasks (run_job)
  participant Graph as Agent 3 Graph + Gemini

  Client->>Router: POST /review-intelligence/jobs/excel (or POST /review-intelligence/jobs)
  Router->>Upload: Bounded upload read + Excel parsing + duplicate ID check
  Router->>Service: start_job(session, reviews, filename)
  Service->>DB: Upsert reviews + insert pending job + commit
  Router->>Bg: Schedule run_job(job_id, reviews, graph, settings)
  Router-->>Client: 202 Accepted (JobCreated)

  Bg->>DB: mark_job_running + load_catalog + commit
  Bg->>Graph: run_agent3_batch (bounded by REVIEW_INTELLIGENCE_CONCURRENCY)
  Graph-->>Bg: BatchAnalysisResponse
  Bg->>DB: save_agent3_results + finish_job (one transaction)

  Client->>Router: GET /review-intelligence/jobs/{job_id}
  Router-->>Client: 200 JobStatusResponse (status=completed)
  Client->>Router: GET /review-intelligence/jobs/{job_id}/results or /excel
  Router->>DB: load_batch_for_export (+ write_agent3_excel to BytesIO)
  Router-->>Client: 200 JobResultsResponse JSON or .xlsx download
```

## Status codes

| Status | Endpoint(s) | Meaning |
|---|---|---|
| `200 OK` | `GET /health`, `GET /review-intelligence/jobs/{job_id}`, `/results`, `/excel`, `GET /brands/{brand_name}/attributes` | Health check (`database: "ok" \| "error"`), job status, results JSON, Excel attachment, or attribute list |
| `201 Created` | `POST /brands/{brand_name}/attributes` | Custom brand attribute validated by `AttributeCatalog` and persisted |
| `202 Accepted` | `POST /review-intelligence/jobs/excel`, `POST /review-intelligence/jobs` | Reviews persisted, pending job created, and `run_job` scheduled |
| `400 Bad Request` | `POST /review-intelligence/jobs/excel` | Unreadable Excel file or missing required columns (`ExcelFormatError`) |
| `404 Not Found` | `GET /review-intelligence/jobs/{job_id}`, `/results`, `/excel` | Unknown `job_id` |
| `409 Conflict` | `GET /review-intelligence/jobs/{job_id}/results`, `/excel`, `POST /brands/{brand_name}/attributes` | Job is `pending`, `running`, or `failed` (not `completed`), or duplicate `attribute_id` |
| `413 Content Too Large` | `POST /review-intelligence/jobs/excel` | Uploaded `.xlsx` file exceeds 5 MB |
| `415 Unsupported Media Type` | `POST /review-intelligence/jobs/excel` | Uploaded file does not have a `.xlsx` extension |
| `422 Unprocessable Content` | `POST /review-intelligence/jobs`, `POST /review-intelligence/jobs/excel`, `POST /brands/{brand_name}/attributes` | Invalid JSON (`<1` or `>500` items), duplicate `review_id`s, zero valid Excel rows (`row_errors`), or invalid parent/cycle |
| `503 Service Unavailable` | `POST /review-intelligence/jobs`, `POST /review-intelligence/jobs/excel` | `GEMINI_API_KEY` not configured (`review_intelligence_graph` is `None`) |

## Key implementation details
- **Early commit before background execution**: `start_job` commits the pending job and upserted reviews before returning `job_id` so `run_job` (which runs in a separate worker session) immediately sees the job and never blocks on uncommitted row locks.
- **Sync SQLAlchemy in threadpool**: `get_db` yields a request-scoped sync `Session` (commit on success, rollback on error), while async endpoints and `run_job` offload DB I/O and Excel parsing/generation via Starlette `run_in_threadpool`.
- **Safe failure recording**: Unhandled errors in `run_job` call `fail_job` with `<ErrorType>` only and log only `job_id` and `error_type` (never review text, PII, or secrets).

## Route naming and legacy alias
- Handlers in `api/routers/review_intelligence.py` are declared once on a private, prefix-less `_routes` router, then mounted twice:
  - `router` → `/review-intelligence/...`, tag `review-intelligence`, shown in OpenAPI.
  - `legacy_router` → `/agent3/...`, `deprecated=True`, `include_in_schema=False`.
- Both prefixes run the same handler functions and dependencies, so their behaviour stays identical. The legacy `/agent3/...` alias stays mounted for backward compatibility with older external callers while `web/` now uses `/review-intelligence/...`. Covered by `tests/unit/test_review_intelligence_routes.py`.
- Excel downloads are named `review_intelligence_<job_id>.xlsx` on both prefixes. The persisted `jobs.type` value stays `"agent3"`.

## Limitations
- **Background job limits**: Jobs run in-process via FastAPI `BackgroundTasks` with `asyncio.Semaphore(REVIEW_INTELLIGENCE_CONCURRENCY)`. If the API server restarts while a job is `running`, that job stops and stays `running` until re-submitted; production scale requires an external queue worker (e.g., Redis + ARQ/Celery).
- **No authentication**: The API exposes no auth/RBAC layer; it is intended for trusted local/internal callers only while keeping `GEMINI_API_KEY` and `DATABASE_URL` strictly server-side in `.env`.

## Interview line
"The FastAPI layer stays thin over `core/`, `api/services/`, and `api/db/`, delegating upload parsing to `review_intelligence_uploads.py`, committing pending jobs before `BackgroundTasks` executes `run_agent3_batch`, and serving reconstructed `JobResultsResponse` JSON or in-memory `BytesIO` Excel downloads without re-running Gemini."
