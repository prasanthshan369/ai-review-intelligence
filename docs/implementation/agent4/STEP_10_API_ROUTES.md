# Agent 4 — Step 10: FastAPI `/response/` routes

**Status:**
- Routes, services, OpenAPI, error mapping: **Implemented**. Unit route tests (no DB) and an end-to-end API test on local PostgreSQL (fake LLM, `FakeEmbedder`, Qdrant `:memory:`) pass.
- Publishing endpoint uses the **Mock** GBP publisher.
- Real Gemini through the API: **Not live-tested**.
- `/review-intelligence/...` and the hidden `/agent3/...` alias are unchanged. `web/` (and its generated `schema.d.ts`) not touched: run `npm run gen:api` when the approval screens are built.

## 1. Endpoints
| Method + path | Purpose | Codes |
|---|---|---|
| `POST /response/jobs` `{review_intelligence_job_id}` | Agent 4 on a completed Agent 3 job, reusing its stored analysis; Published replies skipped | 202, 404, 409, 422, 503 |
| `GET /response/jobs/{job_id}` | Job status/counters | 200, 404, 422 |
| `GET /response/jobs/{job_id}/results` | Per-review `ResponseItem`s + summary counts (current statuses) | 200, 404, 409 |
| `GET /response/jobs/{job_id}/excel` | PDF output workbook (Review Responses + Review Notes) | 200, 404, 409 |
| `GET /response/responses?approval_status=&job_id=&limit=&offset=` | Approval queue | 200, 422 |
| `GET /response/responses/{id}` | One response | 200, 404 |
| `POST /response/responses/{id}/approve` | Pending → Approved (+ Qdrant sync) | 200, 404, 409, 503 |
| `POST /response/responses/{id}/reject` `{reason?}` | → Rejected (+ Qdrant sync) | 200, 404, 409, 503 |
| `PATCH /response/responses/{id}` `{generated_response}` | Human edit: re-check rules + uniqueness, back to Pending | 200, 404, 409, 422, 503 |
| `POST /response/responses/{id}/publish` | Mock GBP publish; failure recorded as `publishing_status=Failed` | 200, 404, 409 |
| `GET /response/brand-voices/{brand_name}` | Stored brand voice | 200, 404 |
| `PUT /response/brand-voices` (`BrandVoice` body) | Create/replace brand voice | 200, 422 |

`{id}` is `ResponseItem.id` (= Qdrant point id for Success rows). A 503 detail carries only the error type, never upstream text.

## 2. Flow of `POST /response/jobs`
router → `enqueue_response_job` → (threadpool) `start_response_job`: source job must be a completed `agent3` job → `load_batch_for_export` (stored reviews + Agent 3 results) → skip Published → `load_brand_voices` (DB) → `build_response_requests` (Step 8) → create `jobs.type="response"` row, commit → background `run_response_job`: mark running → `run_response_batch` → `sync_auto_approved` (Qdrant) → `save_response_results` + finish job → retire replaced reply ids in Qdrant. Any exception marks the job failed with the error type.

## 3. Runtime
`ResponseRuntime` (deps + Mock publisher + settings) is built once at startup (`app.state.response_runtime`) and closed on shutdown. Missing Gemini key or a locked local Qdrant folder disables only Agent 4 routes (503); Agent 3 keeps working.

## 4. Files
`api/routers/response.py`, `api/services/response_jobs.py`, `api/services/response_actions.py`, `api/schemas.py` (`ResponseJobCreate`, `ResponseJobCreated`, `ResponseItem`, `ResponseJobResults`, `ResponseReject`, `ResponseEdit`), `api/dependencies.py` (`get_response_runtime`), `api/main.py` (runtime lifecycle, router), `api/db/job_repository.py` (`finish_job_with_counts`; `finish_job` delegates, Agent 3 behaviour unchanged).

## 5. Tests
- `tests/unit/test_response_routes.py` (21): 503 without runtime, 404/409/503 mapping for every action, 404/409/422 for job create, 202 body, 8 request-validation 422s, OpenAPI surface (and `/agent3` still hidden), startup runtime on/off.
- `tests/integration/test_api_response.py` (2, `@pytest.mark.db`): brand voice → job → results/queue/Excel → approve → publish → mock publish failure (no location) → edit → reject → Excel shows statuses → re-run skips Published; error codes 404/409/422.

## 6. Limitations
- No auth: anyone who can reach the API can approve (out of scope per AGENTS.md).
- Background tasks run in-process (FastAPI `BackgroundTasks`), as for Agent 3.
- Excel upload straight into Agent 4 is not exposed; upload through `/review-intelligence/jobs/excel`, then call `POST /response/jobs` (or use the Step 8 CLI).
