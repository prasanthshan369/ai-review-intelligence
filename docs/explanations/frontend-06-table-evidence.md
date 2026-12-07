# Frontend Step 6: Review Table, Evidence Drawer & Excel Download

Date: 2026-12-07. Status: implemented (`pytest -q`, `pytest -m db`, `mypy core api`, `ruff check .`, `npm run lint`, `npm run typecheck`, `npm test`, and `npm run build` pass; live browser walkthrough not executed).

## Backend Context Addition (`api/` only)

- `api/schemas.py` adds `ReviewContext` (`review_id`, `business_name`, `star_rating`, `review_text`, `reviewer_name`, `review_date`) and `JobResultsResponse(BatchAnalysisResponse)` with `reviews: list[ReviewContext]`.
- `get_completed_job_results` in `api/services/review_intelligence_jobs.py` reuses the `reviews` already returned by `load_batch_for_export`, keeping `core/` and PostgreSQL migrations unchanged while giving the frontend the original review text and ratings for table display and evidence highlighting.

## Review Table (`@tanstack/react-table` v9)

- `buildReviewRows(results, reviews)` (`web/src/features/results/selectors.ts`) joins `Agent3Output[]` with `ReviewContext[]` by `review_id` and supplies safe defaults if a context record is missing.
- `ReviewTable` (`web/src/features/results/ReviewTable.tsx`, using `reviewTableColumns.tsx` and `ReviewTableToolbar.tsx`) uses TanStack Table v9 `useTable` with explicit `tableFeatures`: `rowSortingFeature`, `columnFilteringFeature`, `globalFilteringFeature`, and `rowPaginationFeature` (`20` rows/page).
- Filtering combines the page-level `selectedBusiness` filter with table global text search (`includesString`) and `Sentiment` / `Status` column filters (`equalsString`). Rows support click and keyboard `Enter`/`Space` activation.

## Evidence Highlighting & Drawer Accessibility

- `highlightSegments(text, quote)` and `highlightManySegments` (`web/src/features/results/evidenceHighlight.ts`) normalize text with NFC, casefolding, and collapsed whitespace while mapping matched character intervals back to slices of the original review string.
- Segments are rendered safely as React `<span>` and `<mark>` nodes (never `dangerouslySetInnerHTML`). When a quote has no verbatim match, `highlightSegments` returns a single unmatched segment and `EvidenceDrawer` shows a `"not found verbatim"` warning badge beside that attribute quote.
- `EvidenceDrawer` (`web/src/features/results/EvidenceDrawer.tsx`, composed with `OverallAnalysisCard.tsx` and `EvidenceAttributeCard.tsx`) renders as a right-side `role="dialog" aria-modal="true"` panel, closes on `Escape` or backdrop click, moves focus to the close button on open, and restores focus to the triggering table row on close. Failed rows display only their error message.

## Excel Download (`DownloadExcelButton.tsx`)

- Uses `useMutation(downloadJobExcel)` (`GET /review-intelligence/jobs/{job_id}/excel` in `shared/api/reviewIntelligence.ts` with `responseType: "blob"` and `review_intelligence_<jobId>.xlsx` fallback), triggers a browser download via `URL.createObjectURL` + temporary `<a download>`, revokes the object URL, shows a spinner while pending, and renders `ErrorMessage` on failure.
