# Part 10: Batch runner and attribute aggregation — Review Sentiment & Attribute Intelligence (Agent 3)

Date: 2026-12-07. Status: implemented and unit-tested.

## Concurrency
- `run_agent3_batch` in `core/agents/review_intelligence/batch.py` runs `run_agent3` across reviews with `asyncio.Semaphore(concurrency)` (`REVIEW_INTELLIGENCE_CONCURRENCY`, default `2`) and `asyncio.gather(...)` so results stay in exact input order while bounding concurrent Gemini calls.
- Duplicate `review_id`s are rejected upfront with `ValueError` before any LLM call; an empty batch returns an empty `BatchAnalysisResponse` (`total=0`).

## Attribute Importance formula and rationale
- `compute_attribute_importance` in `core/aggregation/attributes.py` indexes reviews via `core/reviews/indexing.py:index_reviews_by_id` and groups `RowStatus.Success` rows by `(business_name, attribute_id)`, counting total mentions and per-sentiment counts (`Positive`, `Negative`, `Neutral`, `Mixed`), including `is_new=True` attributes.
- `importance = round(mention_count / successful_reviews_of_business, 4)`.
- **Why frequency**: The ProManage PDF asks for `Attribute Importance` without defining a numeric formula; mention frequency across successful reviews per business is deterministic, bounded in `[0, 1]`, easy to explain, and surfaces the attributes driving feedback most often. `Failed` rows are excluded from both numerator and denominator. Results sort by `(business_name, -importance, attribute_id)`.

## Recurring attributes rule
- `find_recurring(importances, min_mentions=...)` (`RECURRING_MIN_MENTIONS`, default `2`) returns `(recurring_positive, recurring_negative)` where `positive_count >= min_mentions` and `negative_count >= min_mentions`.

## Failure handling
- Expected `LLMError` failures are handled inside `run_agent3` as `RowStatus.Failed`.
- Any other per-row `Exception` is caught in `run_agent3_batch`, logged via `logger.exception` with `review_id` only, and converted into `RowStatus.Failed` (`"Unexpected error: <ExceptionType>"`) so one bad row does not abort a bulk job.

## Interview line
"Agent 3's batch runner uses an `asyncio.Semaphore` to cap concurrent Gemini calls while preserving input order and row-level fault isolation, then aggregates per-business frequency-based attribute importance and recurring positives/negatives across successful reviews."
