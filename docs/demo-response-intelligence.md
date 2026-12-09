# Review Response Intelligence Agent (Agent 4) — End-to-End Demo Script (5 Minutes)

This walkthrough demonstrates the **Review Response Intelligence Agent (Agent 4)** in two modes:
- **(a) Unified Agent 3 -> Agent 4 CLI pipeline** (`0:00–2:30`)
- **(b) React UI + FastAPI Approval & Mock Publishing workflow** (`2:30–5:00`)

For the standalone Agent 3 demo, see [docs/demo-review-intelligence.md](demo-review-intelligence.md). For step-by-step browser checks, see [docs/frontend-demo-checklist.md](frontend-demo-checklist.md).

> [!IMPORTANT]
> **Prerequisites before starting**:
> 1. Python 3.11+ `.venv` created and dependencies installed (`pip install -r requirements.txt -r requirements-dev.txt`).
> 2. `.env` copied from `.env.example`.
> 3. **Mode choice**:
>    - **Zero-quota Mock Mode (`LLM_MODE=fake`)**: Uses `FakeStructuredLLM` + `FakeEmbedder` (no API key required; replies are English hash-selected sentences and judge always returns `passed=True`, while regex guardrails still enforce).
>    - **Live Gemini Mode (`LLM_MODE=gemini`, `RESPONSE_EMBEDDING_PROVIDER=gemini`)**: Set `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-3.5-flash-lite` in `.env` (default `gemini-3.8-flash` hit instant HTTP `429` quota errors on test keys during compliance testing).
> 4. **Qdrant local-file lock note**: By default `RESPONSE_QDRANT_PATH=data/qdrant` opens an embedded local Qdrant folder that locks to one process at a time. Pass `RESPONSE_QDRANT_PATH=:memory:` when running CLI demos while `uvicorn` is running, or stop `uvicorn` first.
> 5. For Part (b): PostgreSQL running (`docker compose up -d` or local `createdb`), `.venv/bin/alembic upgrade head` applied, `uvicorn api.main:app --reload` on `:8000`, and `cd web && npm run dev` on `:5173`.

---

## Part (a): Unified CLI Run on 12-Review Sample (`0:00–2:30`)

### 1. Generate or use the 12-review PDF sample workbook & brand voices JSON
```bash
.venv/bin/python scripts/make_response_sample.py
```
This writes 12 reviews covering PDF Agent 4 Section A (`R201`–`R205`: `Good`, `Excellent`, `Good Staff`, `Nice Service`, `Very Good Experience`), bank legal/financial (`B101`), Tamil negative (`R206`), angry escalation (`R207`), refund request (`R208`), medical/food poisoning (`R209`), abusive language (`R210`), and PII + missing `GBP Location ID` (`R211`).

### 2. Run in Mock mode (offline, full 12 rows)
```bash
LLM_MODE=fake RESPONSE_EMBEDDING_PROVIDER=fake RESPONSE_QDRANT_PATH=:memory: \
  .venv/bin/python scripts/run_response_excel.py \
  data/samples/response_sample_input.xlsx \
  data/output/response_output.xlsx \
  --brand-config data/samples/brand_voices.json \
  --agent3-output data/output/response_agent3.xlsx
```
Expected terminal counts:
```text
Loaded 12 valid review(s), 0 invalid row(s).
Agent 4 completed: total=12, succeeded=12, failed=0, flagged=4, approval_required=7, auto_approved=0, low_uniqueness=0
Wrote Agent 3 Excel report to data/output/response_agent3.xlsx
Wrote Agent 4 Excel report to data/output/response_output.xlsx
```

*(Optional quota-safe real Gemini CLI run on the first 2–7 reviews using Flash-Lite):*
```bash
GEMINI_MODEL=gemini-3.5-flash-lite GEMINI_MAX_RETRIES=0 RESPONSE_CONCURRENCY=1 REVIEW_INTELLIGENCE_CONCURRENCY=1 \
  RESPONSE_QDRANT_PATH=:memory: .venv/bin/python scripts/run_response_excel.py \
  data/samples/response_sample_input.xlsx data/output/response_live.xlsx \
  --brand-config data/samples/brand_voices.json --limit 2
```

### 3. Open `data/output/response_output.xlsx` and walk through 4 showcase rows

| Showcase row | Where to look | What to point out |
|---|---|---|
| **`R201`–`R205` (Similar short praise)** | **Sheet 1 (`Review Responses`)** + **Sheet 2 (`Review Notes`)** | Same-brand reviews run sequentially with `BatchMemory` + Qdrant so each reply varies opening and wording; `Response Uniqueness Score` (`1 - max_similarity`) and attempt count appear across Sheet 1 and Sheet 2. |
| **`B101` (Legal + Financial + Refund request)** | **Sheet 1** + **Sheet 2** | Bank review (`"You charged me twice... consumer court!"`) gets `Guardrail Status = Flagged`, `Approval Status = Pending`, and `Review Notes` explains `Legal Complaint` + `Financial Complaint` while avoiding any refund promise. |
| **`R209` / `R210` (Medical / Abusive)** | **Sheet 1** + **Sheet 2** | Guardrail review rules detect food poisoning/doctor (`Medical Complaint`) and profanity (`Abusive Language`), forcing human approval rather than auto-approving. |
| **`R211` (PII + no `GBP Location ID`)** | **Sheet 2 (`Review Notes`)** | Review mentions phone number (`Personal Information` flagged). Because `GBP Location ID` is blank, `Store Check Skipped = Yes` while brand-level uniqueness still runs. |

---

## Part (b): React Approval UI & Mock Publishing (`2:30–5:00`)

Open `http://localhost:5173`:

1. **Upload & Analyse (`/`) — 4 Demo Scenarios**:
   - **Scenario 1 (Agent 3 alone)**: Drop a raw `.xlsx` -> `"Raw Review Excel Detected"` -> keep **Automatically generate replies** **OFF** -> **Start Analysis** -> `/results/:jobId` -> **Download Excel**.
   - **Scenario 2 (Agent 4 alone from Agent 3 export)**: Drop that downloaded Agent 3 v2 Excel on `/` -> `"Agent 3 Output Detected"` -> **Generate Replies** (calls `POST /response/uploads/{id}/start {mode: "replies"}`, zero Agent 3 LLM calls, skips `/results`) -> `/responses?job=<job_id>` -> human approval -> Mock publishing. (Alternatively, click **View Analysis** to inspect `/results/:jobId` first.)
   - **Scenario 3 (Combined manual)**: Raw `.xlsx` -> toggle **OFF** -> **Start Analysis** -> `/results/:jobId` -> click **Generate replies** (`POST /response/jobs`) -> `/responses?job=<job_id>` -> approval -> Mock publishing.
   - **Scenario 4 (Auto mode)**: Raw `.xlsx` -> toggle **Automatically generate replies after Agent 3 completes** **ON** -> **Start Analysis** -> watches `"Analysing reviews (Agent 3)"` (with **View analysis** link) then `"Generating replies (Agent 4)"` -> `/responses?job=<job_id>` -> human approval (never auto-published) -> Mock publishing.
3. **Inspect Summary Tiles & Queue (`/responses`)**:
   - Point out the `GBP publishing: Mock` badge and the 5 clickable summary tiles (`Pending approval`, `Flagged`, `Approved`, `Published (Mock)`, `Failed`) plus `<total> responses · <N> rejected`.
   - Click **Flagged** (or keep **Pending** default) to filter the Approval Queue.
4. **Open Detail Drawer & Test Edit Guardrails (`B101`)**:
   - Click row `B101` to open `ResponseDrawer`. Show the **What to do** guidance box, `Detected issues`, `Why approval is required`, `Uniqueness`, and `Contextual Relevance`.
   - Click **Edit & approve**, enter `"So sorry! We will refund you within 24 hours."`, and click **Save & re-check**. Observe the inline guardrail alert catching `Refund or Compensation Promise` + `Unauthorized Commitment` while returning status to `Pending`.
   - Fix the edit to `"We're sorry for the duplicate charge. Please contact our branch team so they can resolve this safely."`, save & re-check -> rules pass -> click **Approve**.
5. **Mock GBP Publishing & History Tab**:
   - Click **Publish (Mock)** inside the drawer -> status transitions to `Published (Mock)` with UTC timestamp and `mock-gbp-reply-...`.
   - Switch to the **Publishing history** tab and point out the honest banner: *"Demo Mode: Responses are recorded by the Mock GBP Publisher. They are NOT published to a real Google Business Profile."*
   - Note that row `R211` (missing `GBP Location ID`) cleanly demonstrates publish failure handling (`Failed` + retryable in drawer).
6. **Download Agent 4 Excel**: Click **Download Excel** on `/responses?job=<id>` to export `responses_<job_id>.xlsx` reflecting live DB approval and publishing statuses.

### Optional Swagger API Extras (`http://127.0.0.1:8000/docs`)
- **Configure brand voice via DB**: `PUT /response/brand-voices` with an entry from `data/samples/brand_voices.json` (`Brand Settings` UI currently configures custom attributes only; brand voices are managed via API or CLI JSON).
- **Mock GBP Review Import**: `GET /response/gbp/locations` -> pick `"locations/abc-cafe-velachery"` -> `POST /response/gbp/import` to ingest mock GBP reviews into an Agent 3 job, then run `POST /response/jobs`.

---

## Verification Note
- Offline checks pass cleanly: `pytest -q` (`726 passed, 33 deselected`), `mypy core api` (103 files), `ruff check .`, and `web/` `npm test` (`26 files, 106 passed`) + `lint` + `typecheck` + `build`.
- PostgreSQL DB + API integration (`20` tests in `-m db`, incl. `test_api_response.py`) and browser `/responses` fake-mode verification passed in prior implementation steps (`STEP_11_COVERAGE_LIVE.md`, `FRONTEND_02_03_DRAWER_ACTIONS.md`).
- Live Gemini + embeddings end to end passed once on 7 reviews using `gemini-3.5-flash-lite` + `gemini-embedding-2` (`data/output/response_live_lite.xlsx`, `COMPLIANCE_AUDIT.md`); full 12-review live batch, default `gemini-3.8-flash` (`429` quota block), Qdrant server mode, and real GBP publishing remain `Not live-tested` / `Mock`.

