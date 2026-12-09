# Step 12 — Agent 3 & Agent 4 Integration (Unified Upload Flow)

## Goal
Provide a single unified upload page at `/` (`Upload & Analyse`) that accepts both raw review Excel workbooks and Agent 3 v2 exports, while removing the separate upload card from `/responses` (`Replies & Approvals`).

## Key Changes
1. **Backward-Compatible Agent 3 Export (`core/excel/writer.py`, `core/schemas/excel_rows.py`)**:
   - Kept the 2 sheets (`Review Summary`, `Attribute-Level Sentiment`), the 13 PDF Sheet 1 columns, and all 11 Sheet 2 columns identical in name and order.
   - Appended `SHEET1_EXTRA_COLUMNS` (`Brand Name`, `Review Text`, `Star Rating`, `GBP Location ID`, `Reviewer Name`, `Review Date`, `Business Description`) to Sheet 1.
   - Added custom document properties `ari_format = "review_intelligence_export"` and `ari_format_version = "2"`.
2. **Detection & Export Reader (`core/excel/workbook_detection.py`, `core/excel/agent3_export_reader.py`, `core/excel/reader.py`)**:
   - `detect_workbook(path)` inspects custom properties, sheet names, and headers (never the filename), rejecting v1 exports with a clear re-download message.
   - `read_reviews_excel` accepts `sheet_name`, strips punctuation in header normalization, supports aliases, and falls back `Brand Name` -> `Business Name` with a warning.
   - `read_agent3_export` reconstructs `ReviewInput` and `Agent3Output` (including `Analysis failed...` rows) from Sheet 1 + Sheet 2.
3. **Two-Step Upload API & Orchestration (`api/routers/response.py`, `api/services/response_uploads.py`)**:
   - `POST /response/uploads` (201), `POST /response/uploads/{upload_id}/start` (202 with `mode: "view" | "replies"`, `auto_generate_replies: bool`, `demo: bool`), `GET /response/uploads/{upload_id}` (200), `GET /response/template` (200).
   - **Case A (`agent3_export`)**: `mode="view"` imports into PostgreSQL (`agent3-import:<name>`) and returns `review_intelligence_job_id`; `mode="replies"` imports and enqueues Agent 4 directly without re-running Agent 3.
   - **Case B (`raw_reviews`)**: `auto_generate_replies=false` (default) enqueues Agent 3 only; `auto_generate_replies=true` chains Agent 3 -> Agent 4. Human approval remains mandatory (`Pending`, never auto-published).
4. **Unified Frontend (`web/src/features/upload/UnifiedUploadCard.tsx`, `UploadPage.tsx`, `autoRepliesStorage.ts`)**:
   - Single upload page at `/` with 4 stages, Total/Valid/Invalid counts, warnings/row errors, Case A (**View Analysis** / **Generate Replies**), Case B (**Start Analysis** + `ari.autoGenerateReplies` toggle persisted in `localStorage`), and "Try with sample data".
   - Removed `ResponseUploadCard` from `ResponsesPage.tsx`.
