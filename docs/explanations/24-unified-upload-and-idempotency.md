# Unified Upload, Workbook Detection & Idempotent Review Identity

This document explains the Step 12 unified Excel upload pipeline, business-scoped review deduplication, Agent 3 export reuse, and Agent 4 reply protection.

---

## 1. Unified Excel Upload Flow

The frontend exposes a single upload entry point at `/` ([UnifiedUploadCard.tsx](file:///media/devshan/Study_Drive/Info/Study/ai-review-intelligence/web/src/features/upload/UnifiedUploadCard.tsx)), backed by a two-step API in [api/routers/response.py](file:///media/devshan/Study_Drive/Info/Study/ai-review-intelligence/api/routers/response.py) and [api/services/response_uploads.py](file:///media/devshan/Study_Drive/Info/Study/ai-review-intelligence/api/services/response_uploads.py):

1. **Inspect (`POST /response/uploads`)**: Saves the uploaded `.xlsx` file, runs format detection and row validation without starting any LLM job, and returns an `upload_id` with `detected_kind`, row counts, `row_errors`, and `warnings`.
2. **Start (`POST /response/uploads/{upload_id}/start`)**:
   - **Case A (`agent3_export`)**: Imports the pre-computed Agent 3 results into PostgreSQL (`agent3-import:<filename>`) and either finishes immediately for viewing (`mode="view"`) or enqueues an Agent 4 reply job (`mode="replies"`).
   - **Case B (`raw_reviews`)**: Enqueues an Agent 3 analysis job, and when `auto_generate_replies=true`, chains an Agent 4 reply job after Agent 3 completes.
3. **Poll (`GET /response/uploads/{upload_id}`)**: Returns stage progress (`analyzing` → `generating_replies` → `completed` / `failed`) plus `review_intelligence_job_id` and `response_job_id`.
4. **Sample Template (`GET /response/template`)**: Serves [response_sample_input.xlsx](file:///media/devshan/Study_Drive/Info/Study/ai-review-intelligence/data/samples/response_sample_input.xlsx) for both manual download and the "Try with sample data" flow.

---

## 2. Workbook Format Detection

[detect_workbook](file:///media/devshan/Study_Drive/Info/Study/ai-review-intelligence/core/excel/workbook_detection.py) inspects workbook metadata, sheet names, and header columns (never the filename):

- **`agent3_export` (v2)**: Identified by custom document properties `ari_format = "review_intelligence_export"` and `ari_format_version = "2"`, or by the presence of both `Review Summary` and `Attribute-Level Sentiment` sheets with all PDF columns plus the v2 Sheet 1 context columns (`Review Text`, `Star Rating`, etc.).
- **Rejected v1 exports**: Workbooks with `Review Summary` + `Attribute-Level Sentiment` that lack the v2 context columns are rejected as `invalid` with `OLD_EXPORT_V1_REASON` so users re-download from Results instead of guessing missing fields.
- **`raw_reviews`**: Single-sheet (or non-export) workbooks containing all required raw review columns (with punctuation-stripped header normalization and `Brand Name` → `Business Name` fallback).

---

## 3. Agent 3 Analysis & Export Reuse

- **v2 Export Writer ([core/excel/writer.py](file:///media/devshan/Study_Drive/Info/Study/ai-review-intelligence/core/excel/writer.py))**: Keeps the 13 PDF Sheet 1 columns and 11 PDF Sheet 2 columns identical in name and order, appends `SHEET1_EXTRA_COLUMNS` (`Brand Name`, `Review Text`, `Star Rating`, `GBP Location ID`, `Reviewer Name`, `Review Date`, `Business Description`), and writes the v2 custom document properties.
- **v2 Export Reader ([core/excel/agent3_export_reader.py](file:///media/devshan/Study_Drive/Info/Study/ai-review-intelligence/core/excel/agent3_export_reader.py))**: Reconstructs `ReviewInput` and `Agent3Output` (including `Analysis failed: ...` rows) from Sheet 1 + Sheet 2.
- **Reuse**: Uploading a v2 export imports the stored analysis into PostgreSQL in a single transaction without calling Gemini for Agent 3.

---

## 4. Business-Scoped Review Identity & Duplicate Detection

[core/reviews/identity.py](file:///media/devshan/Study_Drive/Info/Study/ai-review-intelligence/core/reviews/identity.py) and [migrations/versions/0003_idempotent_reviews.py](file:///media/devshan/Study_Drive/Info/Study/ai-review-intelligence/migrations/versions/0003_idempotent_reviews.py) prevent cross-business ID collisions and redundant LLM calls:

- **`location_key` (`compute_location_key`)**: Uses `gbp:<normalized_gbp_location_id>` when present, otherwise `biz:<brand_name>::<business_name>`.
- **Dual uniqueness constraints on `reviews`**:
  - `uq_reviews_location_external_id (location_key, external_review_id)` for rows with a `Review ID`.
  - `uq_reviews_content_fingerprint (content_fingerprint)` for rows without a `Review ID` (deterministic SHA-256 over `location_key`, `review_text`, `star_rating`, `reviewer_name`, `review_date`).
- **`content_hash` (`compute_content_hash`)**: SHA-256 over normalized review + business fields.
- **Upload classification (`classify_reviews_for_upload`)**:
  - `new`: No matching review in DB → analyze with Agent 3.
  - `updated`: Matching review exists, but `content_hash` changed or previous analysis failed → re-analyze and upsert.
  - `reused`: Matching review exists with identical `content_hash` and `Success` analysis → skip Agent 3 LLM call and record in `job_reviews` with `disposition='reused'`.

---

## 5. Agent 4 Reply Generation & Existing Reply Protection

Before enqueuing Agent 4, `skippable_response_review_ids` in [api/db/response_repository.py](file:///media/devshan/Study_Drive/Info/Study/ai-review-intelligence/api/db/response_repository.py) protects existing replies from being overwritten:

- **`Published` replies**: Never overwritten.
- **`Approved` replies**: Never overwritten.
- **Unchanged (`reused`) reviews with a `Success`, non-`Rejected` reply**: Reused as-is without regenerating.
- **`Pending` / `Flagged` / `Rejected` / `Failed` replies on `new` or `updated` reviews**: Regenerated; superseded response IDs are retired (`ApprovalStatus.Rejected`) in Qdrant after the new results are saved.
- **Human approval invariant**: Even when `auto_generate_replies=true`, replies are never auto-published (`PublishingStatus.Pending`).

---

## 6. PostgreSQL vs. Qdrant Responsibilities

| Store | Responsibilities |
| :--- | :--- |
| **PostgreSQL** | Source of truth for `brands`, `stores`, `reviews` (including `location_key`, `external_review_id`, `content_hash`, `content_fingerprint`), `jobs`, `job_reviews` (per-job dispositions), `review_analyses`, `attribute_sentiments`, `brand_voices`, and `responses` (approval & Mock publishing state). |
| **Qdrant** | Vector store (`responses` collection, cosine similarity) for Agent 4 uniqueness checks (brand, store, and batch history) and approved prompt examples. Point IDs match `responses.id` (UUID). Configured via `RESPONSE_QDRANT_PATH` (default local file `data/qdrant`, single-process lock) or `RESPONSE_QDRANT_URL` (Qdrant server). |
