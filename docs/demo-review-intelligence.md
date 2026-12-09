# Review Sentiment & Attribute Intelligence Agent (Agent 3) — Demo Script (5 Minutes)

Date: 2026-12-07 (updated 2026-12-08).

This walkthrough demonstrates the **Review Sentiment & Attribute Intelligence Agent (Agent 3)** in two modes *(for the **Review Response Intelligence Agent (Agent 4)** and full Approval UI demo, see [docs/demo-response-intelligence.md](demo-response-intelligence.md))*:
- **(a) CLI batch Excel pipeline** (`0:00–2:30`)
- **(b) FastAPI + PostgreSQL API via Swagger UI** (`2:30–5:00`)

> [!IMPORTANT]
> **Prerequisites before starting**:
> 1. Python 3.11+ `.venv` created (`python3 -m venv .venv`) with dependencies installed (`pip install -r requirements.txt -r requirements-dev.txt`).
> 2. `.env` copied from `.env.example` with a valid `GEMINI_API_KEY` and `DATABASE_URL` pointing to any local PostgreSQL (e.g., `postgresql+psycopg://postgres:postgres@localhost:5432/gbp_review_intelligence`).
> 3. Databases created locally (`createdb gbp_review_intelligence` and `createdb gbp_review_intelligence_test` for tests) or optionally via `docker compose up -d`.
> 4. For live Gemini quota: free-tier `gemini-3.5-flash-lite` enforces 15 requests/minute, which can trigger `LLMRateLimitError` (`429`) on later rows of a 10-review batch—useful to demonstrate failed-row isolation if it occurs, or wait 60s / use higher quota if you want all 10 to succeed.

---

## Part (a): CLI Run on Sample Excel File (`0:00–2:30`)

### 1. Generate the 10-review sample workbook
```bash
.venv/bin/python scripts/make_sample_input.py
```
Expected terminal output:
```text
Wrote 10 sample reviews to .../data/samples/agent3_sample_input.xlsx
```

### 2. Run Agent 3 via the CLI
```bash
.venv/bin/python scripts/run_review_intelligence_excel.py data/samples/agent3_sample_input.xlsx data/output/agent3_output.xlsx
```
Expected terminal output (counts printed automatically):
```text
Loaded 10 valid review(s), 0 invalid row(s).
Batch completed: total=10, succeeded=..., failed=..., importance_rows=..., recurring_positive=..., recurring_negative=...
Wrote Agent 3 Excel report to data/output/agent3_output.xlsx
```

### 3. Open `data/output/agent3_output.xlsx` and walk through 4 showcase rows

| Showcase row | Where to look | What to point out |
|---|---|---|
| **`R102` (5-star sarcasm)** | **Sheet 1 (`Review Summary`)** + **Sheet 2 (`Attribute-Level Sentiment`)** | Input has `Star Rating = 5` with `"Waited 2 hours for a 5 minute check-up. Wonderful time management!"`. Sheet 1 shows `Overall Sentiment = Negative` and `AI Analysis` explains the sarcasm vs 5-star contradiction. Sheet 2 shows `Waiting Time` (`waiting_time`) = `Negative` with verbatim evidence and a concrete `Recommended Improvement Area`. |
| **`R103` (Tamil -> English + verbatim quote)** | **Sheet 1** + **Sheet 2** | Input is Tamil (`"சாப்பாடு ரொம்ப நல்லா இருந்துச்சு, ஆனா பில் ரொம்ப அதிகம்"`). Sheet 1 outputs all summary fields (`Customer Experience`, `Key Topics`, `AI Analysis`) in **English** with `Overall Sentiment = Mixed`. Sheet 2 preserves verbatim Tamil substrings in `Evidence / Review Text` (`food_quality = Positive`, `pricing = Negative`) proved by `core/validation/evidence.py`. |
| **`R105` (`"ok"` minimal review)** | **Sheet 1** + **Sheet 2** | Input is simply `"ok"` (`TrendMart Velachery`, 3★). Sheet 1 reports `Overall Sentiment = Neutral` with modest confidence (`0.5` in the prior sample run) and minimal intent. **Sheet 2 emits 0 rows for `R105`** because no attributes were mentioned—proving the "never guess unmentioned attributes" rule. |
| **Failed row (e.g., `R108`/`R109`/`R110` on 429 quota, or any `LLMError`)** | **Sheet 1** + **Sheet 2** | On **Sheet 1**, the failed review stays in exact batch order with blank `Overall Sentiment` / `Overall Sentiment Score` and `AI Analysis = "Analysis failed: <ErrorType>: <safe message>"` (zero API key or raw review-text leakage). On **Sheet 2**, the failed review is excluded completely, and remaining rows still succeed and compute `Attribute Importance`. |

### What to say (Part a)
- *"First, I generate a 10-review workbook covering all 5 assessment categories—Healthcare, Restaurant, Retail, Banking, and Automobile—plus edge cases."*
- *"When I run `scripts/run_review_intelligence_excel.py`, each review passes through a 3-node LangGraph workflow: Node 1 analyzes overall sentiment and intent, Node 2 extracts only mentioned attributes against category defaults and brand overrides, and the Evidence Check node verifies every quote exists verbatim in the original review."*
- *"In the output workbook, look at `R102`: a 5-star sarcastic review correctly classified as Negative. Look at `R103`: Tamil input analyzed into English summaries while keeping verbatim Tamil evidence on Sheet 2. Look at `R105` (`'ok'`): Neutral on Sheet 1 with zero hallucinated attributes on Sheet 2."*
- *"And if Gemini rate-limits or errors on a row, batch isolation marks just that row Failed in Sheet 1 without crashing the job or leaking API keys or review text."*

---

## Part (b): FastAPI + PostgreSQL Live Demo via Swagger (`/docs`) (`2:30–5:00`)

### 1. Ensure local PostgreSQL is running, apply migrations, and launch the API
```bash
# Ensure local PostgreSQL is running and databases exist (or optionally run: docker compose up -d)
createdb gbp_review_intelligence
createdb gbp_review_intelligence_test
.venv/bin/alembic upgrade head
.venv/bin/uvicorn api.main:app --reload
```
Open `http://127.0.0.1:8000/docs` in the browser.

### 2. Step-by-step clicks in `/docs`
1. **Health check (`GET /health`)**: Click **Try it out -> Execute** -> confirm `200 OK` with `{"status": "ok", "database": "ok"}`.
2. *(Optional 20-second brand highlight)* **Custom attribute (`POST /brands/{brand_name}/attributes`)**:
   - `brand_name`: `Spice Garden`
   - Body: `{"attribute_id": "valet_parking", "name": "Valet Parking", "category": "restaurant", "parent_id": "ambience"}`
   - Returns `201 Created`; subsequent jobs for `Spice Garden` load `valet_parking` automatically from PostgreSQL without changing code.
3. **Upload sample Excel (`POST /review-intelligence/jobs/excel`)**:
   - Upload `data/samples/agent3_sample_input.xlsx`.
   - Returns **`202 Accepted`** with `job_id`, `accepted: 10`, and `row_errors: []`. Copy `job_id`.
4. **Poll job status (`GET /review-intelligence/jobs/{job_id}`)**:
   - Paste `job_id` -> **Execute** until `status` moves from `pending`/`running` to `completed` with `total`, `succeeded`, `failed`.
   - *(Note: calling `/results` or `/excel` before `completed` cleanly returns `409 Conflict`.)*
5. **Inspect JSON & Download Excel**:
   - `GET /review-intelligence/jobs/{job_id}/results` -> returns `JobResultsResponse` (`BatchAnalysisResponse` fields plus `reviews` context metadata).
   - `GET /review-intelligence/jobs/{job_id}/excel` -> downloads `review_intelligence_<job_id>.xlsx` reconstructed directly from PostgreSQL without re-calling Gemini.

### What to say (Part b)
- *"Now the same `core/` Review Sentiment & Attribute Intelligence (Agent 3) pipeline runs behind a thin FastAPI layer backed by PostgreSQL and Alembic migrations."*
- *"First, `/health` confirms PostgreSQL connectivity via `SELECT 1`. On `/review-intelligence/jobs/excel`, uploading the `.xlsx` validates file extension, 5 MB limit, required columns, and row schemas at the boundary, saves the pending job immediately, and returns `202 Accepted` with a `job_id`."*
- *"While `BackgroundTasks` runs `run_agent3_batch` with bounded concurrency, polling `GET /review-intelligence/jobs/{job_id}` shows live progress."*
- *"Once `completed`, `/results` serves the aggregated JSON and `/excel` streams the exact same 2-sheet report reconstructed from PostgreSQL—no duplicate Gemini calls needed."*

---

## Part (c): Unified UI Demo Scenario (Agent 3 Alone)
1. Open `/` (**Upload & Analyse**), drop a raw review `.xlsx` file (`Raw Review Excel Detected`).
2. Leave **Automatically generate replies after Agent 3 completes** **OFF** (default).
3. Click **Start Analysis** -> navigates to `/results/:jobId`, displays charts/evidence, and **Download Excel** exports the 2-sheet v2 workbook.

---

## Verification Note
- Full offline backend check passes (`pytest -q`: `726 passed, 33 deselected`, covering Agent 3 + Agent 4 unit and fake-mode integration suites, including `tests/unit/test_run_agent3_excel.py` and `tests/unit/test_api_validation.py`).
- Live Gemini tests (`13` `@pytest.mark.live` tests total across Agent 3 & Agent 4) and earlier CLI runs passed on `gemini-3.5-flash-lite` (incl. a 7-review end-to-end live run on 2026-12-08 captured in [COMPLIANCE_AUDIT.md](implementation/COMPLIANCE_AUDIT.md)); default `gemini-3.8-flash` hit instant `429` quota exhaustion on test keys and remains `Not live-tested`.
- PostgreSQL DB + API integration (`20` `@pytest.mark.db` tests total, including `tests/integration/test_db_repositories.py` and `tests/integration/test_api_agent3.py` with fake LLM) passed on local PostgreSQL (not re-run in this docs pass); interactive live `uvicorn` + real Gemini browser walkthrough has not been executed here.
