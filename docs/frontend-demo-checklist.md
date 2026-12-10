# Frontend Manual Demo & Browser Verification Checklist

Preconditions:
1. Start PostgreSQL (`docker compose up -d`) and apply migrations (`.venv/bin/alembic upgrade head`).
2. Start FastAPI (`.venv/bin/uvicorn api.main:app --reload`) on `http://localhost:8000` (use `LLM_MODE=fake` + `RESPONSE_EMBEDDING_PROVIDER=fake` for quota-free Mock testing, or `LLM_MODE=gemini` + `GEMINI_MODEL=gemini-3.5-flash-lite` with `GEMINI_API_KEY`).
3. Start Vite (`cd web && npm run dev`) and open `http://localhost:5173`.
4. Sample workbooks already exist under `data/samples/` (or click **Download Sample Workbook** on `/`).

## Part 1: Review Sentiment & Attribute Intelligence (`/`, `/results/:jobId`, `/brands`)

| # | Check | Steps | Expected | Result |
|---|---|---|---|---|
| 1 | Health badge | Load `/` with FastAPI + Postgres running; then stop Postgres or FastAPI briefly | Shows green `API ok` when healthy, amber `DB error` if Postgres is down, red `Backend not reachable` if API is stopped | |
| 2 | Client `.csv` / size validation | On `/`, drop or select a `.csv` file (or `> 5 MB` file) | Inline error (`Only .xlsx files are supported` / `Excel file exceeds 5 MB limit`), submit disabled, no network request sent | |
| 3 | Unified upload + Case A / Case B | On `/`, upload `data/samples/agent3_sample_input.xlsx` (Case B) with toggle OFF -> **Start Analysis**; then upload an Agent 3 v2 export (Case A) -> **View Analysis** or **Generate Replies**; then test Case B with toggle ON | Stages 1–3 + detected badge + counts show; Case B OFF -> `/results/:jobId`; Case A **Generate Replies** -> `/responses?job=<id>` directly; Case B ON -> two-phase progress -> `/responses?job=<id>` with replies `Pending` | |
| 4 | Results in light & dark themes | Open `/results/:jobId`; toggle Light / Dark in header and reload | Summary cards, sentiment donut, stacked bars, and recurring lists render cleanly in both modes with no theme flash on reload; first visit defaults to dark | |
| 5 | Business filter | Select a specific business in `Top Attributes by Importance` `<select>` | Top attributes chart, recurring issues/strengths, and review table all filter to that business; `All businesses` restores all rows | |
| 6 | Review table + drawer + `Esc` | Search/filter/sort in table; click or press `Enter` on a row; press `Esc` | Right-side `EvidenceDrawer` opens with `<mark>`-highlighted quotes (or `not found verbatim` badge); `Esc` closes drawer and returns focus to the row | |
| 7 | Excel download | Click `Download Excel` in `ResultsPage` header | Spinner shows while pending; browser downloads `review_intelligence_<job_id>.xlsx` with Sheet 1 & Sheet 2 | |
| 8 | Brand custom attribute + `409` | Go to `/brands`, enter `Spice Garden`, wait `~400ms`, add `Valet Parking` under `Restaurant / Hotel` (`parent_id: ambience`); re-submit same ID | `Valet Parking` appears indented under `Ambience` with `Custom` badge; duplicate submit displays `This attribute_id already exists in this category` | |
| 9 | New attribute in next job | Upload a new `.xlsx` review mentioning valet parking for `Spice Garden` and inspect `/results/:jobId` | Newly created job extracts `Valet Parking` (previously completed jobs stay unchanged) | |

## Part 2: Review Response Intelligence & Approvals (`/responses`)

| # | Check | Steps | Expected | Result |
|---|---|---|---|---|
| 10 | Sample download + analysis | Load `/`, click **Download Sample Workbook**, then click **Run Sample Analysis** in **How it works** | Downloads `response_sample_input.xlsx` cleanly (9 multi-category sample reviews `R101`–`R109`); the sample analysis runs with simulated AI | |
| 11 | Generate replies CTA & polling | On completed `/results/:jobId`, click primary **Generate replies** button | Calls `POST /response/jobs`, opens `/responses?job=<id>`, polls `GET /response/jobs/{id}` every `2s`, then displays summary tiles + table | |
| 12 | Actionable summary tiles & filter tabs | Click **Flagged**, **Pending approval**, and **Approved** summary tiles | Each tile switches/highlights the matching Approval queue filter (`Flagged` surfaces sensitive/flagged rows; `Pending` is default) | |
| 13 | Response drawer details & Edit + re-check | Click row `R108`; inspect **What to do**, `Detected issues`, `Contextual Relevance`; click **Edit & approve**, enter `"So sorry! We will refund you within 24 hours."`, click **Save & re-check** | Guardrail banner shows `Flagged` (`Refund or Compensation Promise` + `Unauthorized Commitment`) and keeps status `Pending` | |
| 14 | Approve & Mock GBP publish | Replace edit with a safe apology (no refund promise), **Save & re-check** -> **Approve** -> **Publish (Mock)** | Status updates to `Published (Mock)` with UTC timestamp and `mock-gbp-reply-...` ID; drawer stays responsive | |
| 15 | Publishing history tab & demo notice | Switch to **Publishing history** tab; check published row and failed publish (e.g. `R109` missing `GBP Location ID`) | Shows exact Mock GBP notice banner, published row with date & `Mock GBP`, and failed row with `—` date + error (`Retry publish (Mock)` in drawer) | |
| 16 | Export Agent 4 Excel | Click **Download Excel** on `/responses?job=<id>` | Downloads `responses_<job_id>.xlsx` containing `Review Responses` (11 PDF columns) and `Review Notes` | |
