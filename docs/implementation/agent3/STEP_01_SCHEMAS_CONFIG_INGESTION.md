# Agent 3 — Step 1: Schemas, Config & Ingestion

**Status:**
- Configuration (`REVIEW_INTELLIGENCE_*`, legacy `AGENT3_CONCURRENCY` alias), Pydantic contracts (`ReviewInput`, `ReviewAnalysis`, `AttributeSentiment`, `Agent3Output`, `BatchAnalysisResponse`, Excel rows), Excel reader (`read_reviews_excel`), and sample workbooks: **Implemented** (unit-tested).
- Mock GBP review import channel (`core/gbp/review_source.py`): **Mock** (reads local JSON shaped like GBP `reviews.list`; real GBP OAuth/API adapter is **Pending**).

Concepts and Excel column mapping are introduced in [docs/explanations/11-excel.md](../../explanations/11-excel.md) and [docs/explanations/14-fake-llm-mode.md](../../explanations/14-fake-llm-mode.md). This document covers the implementation.

---

## 1. Purpose and Responsibilities

Provide typed configuration, strict Pydantic v2 domain contracts, and boundary ingestion for the **Review Sentiment & Attribute Intelligence Agent (Agent 3)**:
- Load environment settings with `.env` support and secret masking (`SecretStr`).
- Validate every customer review at ingestion before any LLM call runs.
- Parse `.xlsx` workbooks tolerantly per row (capturing malformed or duplicate rows in `ReadResult.errors` without exposing review text or aborting valid rows).
- Optionally ingest GBP-shaped reviews through the `ReviewSource` seam (`MockGBPReviewSource`).

Out of scope in this layer: LLM calls, attribute catalog filtering, LangGraph orchestration, and DB persistence.

---

## 2. Architecture and Folders

```text
core/
  config.py                        Settings (BaseSettings), get_settings()
  logging_config.py                configure_logging()
  schemas/
    enums.py                       Sentiment, RowStatus (+ Agent 4 statuses)
    review.py                      ReviewInput
    analysis.py                    ReviewAnalysis, AttributeSentiment, AttributeAnalysisResult
    attributes.py                  AttributeDefinition
    output.py                      Agent3Output, AttributeImportance, BatchAnalysisResponse
    excel_rows.py                  SHEET1_*, SHEET2_*, ReviewSummaryRow, AttributeSentimentRow, ReadResult, RowError
  excel/
    reader.py                      read_reviews_excel(), ExcelFormatError
  gbp/
    review_source.py               ReviewSource, MockGBPReviewSource, gbp_review_to_input()
scripts/
  make_sample_input.py             Generates 10-review 5-category sample workbook
  make_ui_sample.py                Generates 5-review Spice Garden UI test workbook
data/samples/
  agent3_sample_input.xlsx         Committed 10-review sample workbook
  spice_garden_ui_test.xlsx        Committed 5-review Spice Garden sample workbook
  mock_gbp_reviews.json            Mock GBP reviews.list fixture
```

---

## 3. Important Classes and Functions

| Name | Kind | Role |
|---|---|---|
| `Settings` | `BaseSettings` | Validates env settings including `llm_mode`, `gemini_*`, `evidence_correction_retries`, `review_intelligence_concurrency`, `recurring_min_mentions`, `review_intelligence_supported_languages`, `database_url`, and `response_*`. |
| `ReviewInput` | Pydantic model | Strict input contract (`extra="forbid"`, `str_strip_whitespace=True`) with required `review_id`, `brand_name`, `business_name`, `business_category`, `review_text`, `star_rating` (`1..5`) and optional `business_description`, `gbp_location_id`, `reviewer_name`, `review_date`. |
| `ReviewAnalysis` | Pydantic model | Node 1 structured output (`overall_sentiment`, `overall_confidence` `0..1`, `customer_experience`, `key_topics`, `positive_aspects`, `negative_aspects`, `complaint_categories`, `customer_intent`, `ai_analysis`). |
| `AttributeSentiment` | Pydantic model | Node 2 per-attribute output (`attribute_id`, `attribute`, `parent_attribute`, `attribute_category`, `sentiment`, `confidence` `0..1`, `customer_feedback`, `evidence`, `recommended_improvement_area`, `is_new`). Rejects non-`None` `recommended_improvement_area` unless sentiment is `Negative` or `Mixed`. |
| `Agent3Output` | Pydantic model | Per-review result (`Success` requires `analysis`; `Failed` requires `error`). |
| `BatchAnalysisResponse` | Pydantic model | Enforces `total == len(results) == succeeded + failed`, matching status counts, and unique `review_id`s across results. |
| `AttributeImportance` | Pydantic model | Enforces `mention_count == positive_count + negative_count + neutral_count + mixed_count` and `0.0 <= importance <= 1.0`. |
| `read_reviews_excel(path)` | Reader | Opens `.xlsx` read-only with `openpyxl`, maps headers case/space-insensitively, collects `ReviewInput` and `RowError`s with Excel row numbers (`>= 2`). |
| `MockGBPReviewSource` | `Mock` adapter | Loads `mock_gbp_reviews.json` and maps GBP `starRating` (`ONE`..`FIVE`), `comment`, `reviewer.displayName`, and `createTime` into `ReviewInput` via `gbp_review_to_input`. |

---

## 4. Input -> Processing -> Output (Ingestion)

### Excel Column Mapping (`core/excel/reader.py`)
Headers are normalized with `re.sub(r"[\s_]+", "", str(raw)).lower()` and mapped via `_HEADER_TO_FIELD`:

| Header Column | Required | Field on `ReviewInput` | Parsing / Validation Notes |
|---|---|---|---|
| `Review ID` | Yes | `review_id` | Non-empty string; whole-number floats coerced cleanly; duplicates skipped as `RowError` |
| `Business Name` | Yes | `business_name` | Non-empty string |
| `Brand Name` | Yes | `brand_name` | Non-empty string (used as brand key for custom attributes) |
| `Business Category` | Yes | `business_category` | Non-empty string |
| `Review Text` | Yes | `review_text` | Non-empty string (original review text preserved for evidence matching) |
| `Star Rating` | Yes | `star_rating` | Whole integer `1..5`; rejects booleans, decimals, and out-of-range numbers |
| `GBP Location ID` | No | `gbp_location_id` | Optional string |
| `Reviewer Name` | No | `reviewer_name` | Optional string |
| `Review Date` | No | `review_date` | Excel `date`/`datetime` or ISO `YYYY-MM-DD` string |
| `Business Description` | No | `business_description` | Optional string passed into prompts |

Missing required headers, duplicate mapped headers, unreadable/corrupt `.xlsx` files, or empty sheets raise `ExcelFormatError`. Individual invalid rows become `RowError` entries whose `reason` strips raw `review_text` (`_sanitize_reason`).

---

## 5. Concrete Example (`R101` from `scripts/make_sample_input.py`)

- Input row: `R101`, `CarePlus Clinic`, `CarePlus Clinic Adyar`, `Hospital / Healthcare`, `star_rating=3`, `"The staff were very polite and the service was quick, but the waiting room was dirty and prices are way too high."`
- Validated `ReviewInput` passes cleanly into Node 1 & Node 2; rating `3` is preserved as supporting context only, while `recommended_improvement_area` on any `Negative`/`Mixed` `AttributeSentiment` validates in `core/schemas/analysis.py`.
- Any blank review (or rating `6`) emits a `RowError(row_number=..., reason=...)` without halts or text leakage.

---

## 6. Configuration & Legacy Alias

- `review_intelligence_concurrency` (`default=2`, `ge=1`) accepts `REVIEW_INTELLIGENCE_CONCURRENCY` first, falling back to deprecated `AGENT3_CONCURRENCY` via Pydantic `AliasChoices`.
- `review_intelligence_supported_languages` defaults to `"English, Tamil, Hindi"`.
- `llm_mode` defaults to `"gemini"`; `"fake"` swaps Gemini for `FakeStructuredLLM` (`Mock`).

---

## 7. Verification & Tests

Offline tests collected and passing in `pytest -q` (`726 passed, 33 deselected` overall):
- `tests/unit/test_config.py` (9 tests): `.env` loading, defaults, validation bounds, and `REVIEW_INTELLIGENCE_CONCURRENCY` / `AGENT3_CONCURRENCY` precedence.
- `tests/unit/test_schemas.py` (42 tests): `ReviewInput`, `ReviewAnalysis`, `AttributeSentiment` improvement-area rules, `Agent3Output` status invariants, `BatchAnalysisResponse` counts/duplicate checks, and exact Excel column alias ordering.
- `tests/unit/test_excel_reader.py` (6 tests): valid sheets, optional fields/dates, missing required headers (`ExcelFormatError`), malformed rows, duplicate `Review ID` isolation, and no review text leakage in `RowError`.
- `tests/unit/test_gbp_review_source.py` + `tests/unit/test_logging_config.py` (3 tests): Mock GBP source validation and logging config.

---

## 8. Limitations

- `MockGBPReviewSource` reads a local JSON fixture only; live GBP ingestion via Google APIs is **Pending** (no GBP API access).
- `ReviewInput.review_id` is treated as globally unique across brands/stores in persistence and batch indexing.

**Next step:** [Step 2 — Taxonomy, Prompts & Analysis Nodes](STEP_02_TAXONOMY_PROMPTS_NODES.md)

