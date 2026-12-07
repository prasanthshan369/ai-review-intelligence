# Part 11: Excel input reader and Review Intelligence (Agent 3) output writer

Date: 2026-12-07. Status: implemented and unit-tested.

## Input and output columns
- **Input (`core/excel/reader.py`)**: `read_reviews_excel` maps headers case- and space-insensitively across `Review ID`, `GBP Location ID`, `Business Name`, `Brand Name`, `Business Category`, `Review Text`, `Star Rating`, `Reviewer Name`, `Review Date`, and optional `Business Description`. Missing required columns raise `ExcelFormatError`; row validation errors and duplicate `Review ID`s go to `ReadResult.errors` with Excel row numbers (without leaking review text).
- **Output (`core/excel/writer.py`)**: `write_agent3_excel` indexes reviews via `core/reviews/indexing.py:index_reviews_by_id` and writes two sheets using `ReviewSummaryRow` (`Review Summary`, 13 PDF columns) and `AttributeSentimentRow` (`Attribute-Level Sentiment`, 11 PDF columns) with bold headers, frozen top row, and bounded column widths.
  - Sheet 1 joins list fields with `"; "`, uses the first `complaint_categories` entry, formats `Processing Date` in UTC, and looks up `Attribute Importance` on Sheet 2 by `(business_name, attribute_id)`.

## Failed-row rule
- The assessment PDF defines no row status column on Sheet 1. Failed `Agent3Output` rows still appear on Sheet 1 in batch order with empty sentiment/score cells and `AI Analysis = "Analysis failed: <error>"`, and emit zero rows on Sheet 2.

## Formula injection protection
- All string cells force `cell.data_type = "s"` after assignment in `openpyxl` so values starting with `=`, `+`, `-`, or `@` keep their exact original text without being stored or evaluated as Excel formulas.

## Interview line
"Excel I/O isolates malformed input rows with Excel row numbers without halting valid reviews, preserves exact 2-sheet PDF columns with `Business Name`-scoped importance lookup, and forces literal string cell types (`data_type='s'`) to prevent formula injection without altering review text."
