# Agent 4 Frontend — F1: response dashboard + approval queue

**Status:** Implemented. Browser-checked once in fake mode (Mock LLM, Mock embeddings, local PostgreSQL test DB). Real Gemini through the UI: Not live-tested.

## What
- Route `/responses` (nav "Review Response Intelligence Agent"), optional `?job=<reply job id>`.
- "Generate replies" button on a completed analysis results page → `POST /response/jobs` → opens `/responses?job=<id>`; 503/409/422 shown with the backend message.
- With `?job=`: polls the reply job every 2 s (TanStack Query `refetchInterval`) until completed, shows progress or the job error, then lists that job's responses and offers the Excel download.
- Summary tiles: Total, Pending approval, Flagged, Approved, Rejected, Published, Failed (publish + generation failures, split in the badge).
- Approval queue (TanStack Table v9, sortable, 20 per page) with filters All / Pending (default) / Flagged / Approved / Rejected; columns Review ID, Business, Review, Sentiment, Generated response, Uniqueness, Guardrail, Approval, Publishing.

## Files
`web/src/features/approvals/` — `ResponsesPage.tsx`, `ResponseSummaryCards.tsx`, `ApprovalQueueTable.tsx`, `approvalQueueColumns.tsx`, `responseSelectors.ts`, `useResponses.ts`, `GenerateRepliesButton.tsx`, `ResponseExcelButton.tsx`; `app/router.tsx`, `app/layout/AppLayout.tsx`, `features/results/ResultsPage.tsx` (button).

## Decisions
- Counts and filters run client-side over one list call (`limit=500`, the backend max). Flagged is a guardrail status, not an approval status, so the backend `approval_status` filter can't express it. A warning appears if 500 rows come back.
- Generation failures only show under "All" (nothing to approve).
- Folder is `features/approvals` as AGENTS.md planned.

## Tests
`responseSelectors.test.ts` (5), `ResponsesPage.test.tsx` (6: counts, default Pending queue, filters, job polling, job-scoped list + Excel, failed job, list error), `GenerateRepliesButton.test.tsx` (2).
