# Agent 3 — Step 4: Batch Runner, Aggregation, Excel Writer & CLI

**Status:**
- `run_agent3_batch`, `compute_attribute_importance`, `find_recurring`, `not_mentioned_by_review`, `write_agent3_excel`, shared `core/excel/sheets.py`, and `scripts/run_review_intelligence_excel.py`: **Implemented** (unit-tested).
- Live CLI run: exercised once on `gemini-3.5-flash-lite` (`agent3_sample_input.xlsx` earlier and 7 reviews on 2026-12-08); default `gemini-3.8-flash` hit `429` and stays **Not live-tested**.

Concepts are explained in [docs/explanations/10-batch-aggregation.md](../../explanations/10-batch-aggregation.md) and [docs/explanations/11-excel.md](../../explanations/11-excel.md). This document covers the implementation.

---

## 1. Purpose and Responsibilities

Execute Agent 3 across batches of reviews, aggregate business-level insights cleanly in pure Python, and export exact ProManage PDF Excel sheets:
- Bound concurrent LLM calls cleanly using `asyncio.Semaphore` while preserving exact input order and isolating unexpected per-row errors.
- Compute per-business attribute importance (`mention_count / successful_reviews_of_business`) and recurring positive/negative themes.
- Track configured attributes *not mentioned* in each successful review (`PDF A.6`, without inventing sentiment).
- Write exact 2-sheet Excel output (`Review Summary`, `Attribute-Level Sentiment`) with formula-injection protection and failed-row isolation.
- Provide a standalone CLI runner (`scripts/run_review_intelligence_excel.py`).

---

## 2. Architecture and Folders

```text
core/
  reviews/indexing.py                     index_reviews_by_id()
  agents/review_intelligence/batch.py     run_agent3_batch()
  aggregation/
    attributes.py                         compute_attribute_importance(), find_recurring()
    not_mentioned.py                      not_mentioned_attributes(), not_mentioned_by_review()
  excel/
    sheets.py                             write_sheet(), resolve_output_target() (shared with Agent 4)
    writer.py                             write_agent3_excel(), _build_summary_row(), _build_attribute_row()
scripts/
  run_review_intelligence_excel.py        CLI entry point (Excel -> Agent 3 -> Excel)
```

---

## 3. Important Classes and Functions

| Name | Kind | Role |
|---|---|---|
| `run_agent3_batch(...)` | Async orchestrator | Rejects duplicate `review_id` upfront (`ValueError`), runs `run_agent3` under `asyncio.Semaphore(concurrency)`, isolates any unexpected `Exception` per row (`"Unexpected error: <ExceptionType>"`, logs `review_id` + `error_type` only), and returns `BatchAnalysisResponse`. |
| `compute_attribute_importance(...)` | Pure aggregator | Groups `RowStatus.Success` rows by `(business_name, attribute_id)` (deduping within a single review), counts per-sentiment mentions, computes `round(mention_count / successful_reviews_of_business, 4)`, includes `is_new=True` attributes, and sorts by `(business_name, -importance, attribute_id)`. |
| `find_recurring(importances, min_mentions)` | Pure aggregator | Splits `importances` into `recurring_positive` (`positive_count >= min_mentions`) and `recurring_negative` (`negative_count >= min_mentions`). |
| `not_mentioned_by_review(...)` | Pure helper (`PDF A.6`) | Lists configured attribute `name`s (`category defaults + brand custom`) absent from `result.attributes` for each `RowStatus.Success` review (returns `[]` for `Failed` rows; excludes `is_new` attributes). |
| `write_agent3_excel(path, reviews, batch)` | Excel writer | Writes `Review Summary` (13 PDF columns) and `Attribute-Level Sentiment` (11 PDF columns) to file path or `BytesIO`, with bold frozen headers and bounded column widths (`12..50`). |
| `write_sheet(...)` | Shared helper | Assigns every string cell `cell.data_type = "s"` so values starting with `=`, `+`, `-`, or `@` are stored verbatim without formula execution. |

---

## 4. Excel Output & Failed-Row Contract

- **Sheet 1 (`Review Summary`, 13 columns)**: `Review ID`, `Business Name`, `Business Category`, `Overall Sentiment`, `Overall Sentiment Score`, `Customer Experience`, `Key Topics`, `Positive Aspects`, `Negative Aspects`, `Customer Intent`, `Complaint Category` (first entry of `complaint_categories`), `AI Analysis`, `Processing Date` (UTC `YYYY-MM-DD HH:MM:SS UTC`).
  - Failed rows remain in exact batch order on Sheet 1 with `Overall Sentiment = None`, `Overall Sentiment Score = None`, blank summary/aspect columns, and `AI Analysis = "Analysis failed: <error>"`.
- **Sheet 2 (`Attribute-Level Sentiment`, 11 columns)**: `Review ID`, `Attribute`, `Sentiment`, `Customer Feedback`, `Attribute ID`, `Parent Attribute`, `Attribute Category`, `Sentiment Confidence`, `Evidence / Review Text`, `Attribute Importance`, `Recommended Improvement Area`.
  - Failed rows emit **zero** rows on Sheet 2 and are excluded from both numerator and denominator of `Attribute Importance`.

---

## 5. Concrete CLI Execution

```bash
.venv/bin/python scripts/run_review_intelligence_excel.py \
  data/samples/agent3_sample_input.xlsx data/output/agent3_output.xlsx
```

Note: `scripts/run_review_intelligence_excel.py` always constructs `GeminiClient(settings)` (real Gemini mode; use the FastAPI + UI stack with `LLM_MODE=fake`, or `scripts/run_response_excel.py --agent3-output ...`, for offline fake-LLM Agent 3 Excel generation).

---

## 6. Verification & Tests

Offline tests collected and passing in `pytest -q`:
- `tests/unit/test_review_indexing.py` (3 tests): `index_reviews_by_id` unique lookup and duplicate error.
- `tests/unit/test_review_intelligence_batch.py` (5 tests): preserves order under concurrency limit, rejects duplicate `review_id`, empty batch, catches unexpected per-row errors safely without crashing remaining rows.
- `tests/unit/test_attribute_aggregation.py` (5 tests): frequency formula, separate businesses, failed row excluded from counts, `find_recurring` thresholds, `min_mentions < 1` error.
- `tests/unit/test_not_mentioned_attributes.py` (5 tests): PDF A.6 unmentioned configured names, brand custom attribute inclusion, `is_new` exclusion, failed rows return `[]`.
- `tests/unit/test_excel_writer.py` (2 tests): exact Sheet 1 / Sheet 2 column names and order, failed rows on Sheet 1 + omitted from Sheet 2, business-scoped importance lookup, formula injection `data_type == "s"`, Tamil/Hindi Unicode text.
- `tests/unit/test_run_agent3_excel.py` (5 tests): CLI pipeline with fake LLM (`run_excel`), malformed row reporting, empty/invalid input handling, exit codes.

**Next step:** [Step 5 — PostgreSQL Persistence & FastAPI](STEP_05_PERSISTENCE_AND_API.md)

