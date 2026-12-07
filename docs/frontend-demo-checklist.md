# Frontend Manual Demo & Browser Verification Checklist

Preconditions:
1. Start PostgreSQL (`docker compose up -d`) and apply migrations (`.venv/bin/alembic upgrade head`).
2. Start FastAPI (`.venv/bin/uvicorn api.main:app --reload`) on `http://localhost:8000`.
3. Start Vite (`cd web && npm run dev`) and open `http://localhost:5173`.
4. Generate sample workbook if needed (`.venv/bin/python scripts/make_sample_input.py`).

| # | Check | Steps | Expected | Result |
|---|---|---|---|---|
| 1 | Health badge | Load `/` with FastAPI + Postgres running; then stop Postgres or FastAPI briefly | Shows green `API ok` when healthy, amber `DB error` if Postgres is down, red `Backend not reachable` if API is stopped | |
| 2 | Client `.csv` / size validation | On `/`, drop or select a `.csv` file (or `> 5 MB` file) | Inline error (`Only .xlsx files are supported` / `Excel file exceeds 5 MB limit`), submit disabled, no network request sent | |
| 3 | Upload + polling + refresh | Upload `data/samples/agent3_sample_input.xlsx` and press `F5` while `pending`/`running` | `202` sets `?job=<id>`, shows `Accepted N reviews` (before refresh), refreshes keep polling every `2s` until `completed` with `View results` link | |
| 4 | Results in light & dark themes | Open `/results/:jobId`; toggle Light / Dark / System in header and reload | Summary cards, sentiment donut, stacked bars, and recurring lists render cleanly in both modes with no theme flash on reload | |
| 5 | Business filter | Select a specific business in `Top Attributes by Importance` `<select>` | Top attributes chart, recurring issues/strengths, and review table all filter to that business; `All businesses` restores all rows | |
| 6 | Review table + drawer + `Esc` | Search/filter/sort in table; click or press `Enter` on a row; press `Esc` | Right-side `EvidenceDrawer` opens with `<mark>`-highlighted quotes (or `not found verbatim` badge); `Esc` closes drawer and returns focus to the row | |
| 7 | Excel download | Click `Download Excel` in `ResultsPage` header | Spinner shows while pending; browser downloads `review_intelligence_<job_id>.xlsx` with Sheet 1 & Sheet 2 | |
| 8 | Brand custom attribute + `409` | Go to `/brands`, enter `Spice Garden`, wait `~400ms`, add `Valet Parking` under `Restaurant / Hotel` (`parent_id: ambience`); re-submit same ID | `Valet Parking` appears indented under `Ambience` with `Custom` badge; duplicate submit displays `This attribute_id already exists in this category` | |
| 9 | New attribute in next job | Upload a new `.xlsx` review mentioning valet parking for `Spice Garden` and inspect `/results/:jobId` | Newly created job extracts `Valet Parking` (previously completed jobs stay unchanged) | |
