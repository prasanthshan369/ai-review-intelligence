# Frontend Step 4: Excel Upload & Job Status Polling

Date: 2026-12-07. Status: implemented (`npm run lint`, `npm run typecheck`, `npm test`, and `npm run build` pass; live browser + FastAPI walkthrough not executed in this step).

## Upload-to-Completion Flow

```mermaid
sequenceDiagram
  participant User
  participant UploadForm as UploadForm + useCreateExcelJob
  participant URL as URL (?job=id)
  participant JobCard as JobStatusCard + useJobStatus
  participant API as FastAPI (/review-intelligence/jobs/...)

  User->>UploadForm: Pick or drop .xlsx (<= 5 MB)
  UploadForm->>API: POST /review-intelligence/jobs/excel (multipart "file")
  API-->>UploadForm: 202 JobCreated { job_id, accepted, row_errors }
  UploadForm->>URL: Set ?job=<job_id>
  Note over UploadForm: Accepted count & row_errors stay in mutation state only (cleared on refresh)
  URL->>JobCard: Render JobStatusCard(jobId)
  loop Every 2000ms while pending or running
    JobCard->>API: GET /review-intelligence/jobs/{job_id}
    API-->>JobCard: JobStatusResponse
  end
  Note over JobCard: Stop polling on completed, failed, or error (404 / 422)
```

1. **Client validation before upload (`UploadForm.tsx`, `fileValidation.ts`)**: Rejects non-`.xlsx` extensions, empty files, and files over `5 MB` (mirrored from `MAX_EXCEL_BYTES` in `api/services/review_intelligence_uploads.py`; the backend remains authoritative).
2. **Upload transfer vs. batch processing (`useCreateExcelJob.ts`)**: `createExcelJob` (`shared/api/reviewIntelligence.ts`) tracks HTTP multipart upload percent (`0–100%`) while sending the workbook; on `202 JobCreated`, `UploadPage` writes `?job=<job_id>` to the URL so refreshing keeps tracking the job. Transient `accepted` count and `row_errors` ("Skipped rows" table) live only in TanStack Query mutation state.
3. **Polling (`useJobStatus.ts`)**: Keyed by `reviewIntelligenceKeys.job(id)` (`shared/api/queryKeys.ts`), enabled only when `id` is non-empty, polling every `2000ms` while `status` is `pending` or `running`, and returning `false` on `completed`, `failed`, or query error (`404` unknown job, `422` invalid UUID).

## Processing Percentage (updated 2026-12-09)

This section originally explained why there was no percentage bar. That is no longer true: both batch runners now report each finished review (`on_review_complete` in `run_agent3_batch`, `on_response_complete` in the Agent 4 batch), and the job services increment `succeeded` / `failed` as they go (`increment_job_counts`). The upload page's `WorkflowProgressPanel` shows a live percentage for review analysis and for reply generation, fed by `useUploadWorkflowTracking`.

Original notes, kept for history:

- In `api/services/review_intelligence_jobs.py` and `api/db/job_repository.py`, `create_job` inserts `status="pending"` with `succeeded=0` and `failed=0`, and `_mark_running_and_load_catalog` updates `status="running"` without changing counters.
- `run_agent3_batch` completes the entire batch in memory before `_save_and_finish` (`finish_job`) persists `succeeded` and `failed` in one transaction.
- Because intermediate per-review progress is not stored while `pending`/`running`, `JobStatusCard` shows a spinner, `"Analyzing N reviews…"`, and formatted elapsed time (`formatJobTime.ts`) rather than a misleading percentage bar, with `RetryableError` (`shared/ui/RetryableError.tsx`) handling retryable polling errors.
