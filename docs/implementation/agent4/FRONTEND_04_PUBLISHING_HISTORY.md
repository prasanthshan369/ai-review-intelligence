# Agent 4 Frontend — F4: Publishing History (Mock)

**Status:** Implemented, frontend only. No backend, DB or API change. Publishing remains **Mock** (nothing reaches Google).

## What
- The Agent 4 page (`/responses`) now has two tabs: **Approval queue** (default, unchanged) and **Publishing history**.
- Publishing history shows only rows with a real publish attempt: `publishing_status` Published or Failed on a generated reply. Pending/never-published and generation-failed rows are excluded; no records are created.
- Columns: Review ID, Business, Review, Generated response, Publishing status (**Published (Mock)** / **Failed** badge), Published date & time, Publisher (**Mock GBP**), Details (mock reply id, or the error for failures).
- **Failed rows never show a date:** `published_at` is null for failures (backend rule), so the cell shows `—` and Details shows `error_details`.
- Filters All / Published / Failed (`publishing_status` values the backend supports). Sorted newest publish first; undated failures last.
- Empty state: "No publishing history yet. Approve a reply and use Publish (Mock)."
- Notice, exact text: "Demo Mode: Responses are recorded by the Mock GBP Publisher. They are NOT published to a real Google Business Profile."
- Rows open the same detail drawer (Retry publish (Mock) is available there for failures).
- After a successful or failed publish the cached row is replaced and the response list is **refetched** (`invalidateQueries`), so the history reflects the server.

## Data source
`GET /response/responses` (already loaded by the page; limit 500) → `publishing_status`, `published_at`, `published_reply_id`, `error_details`, `review.review_text`. The DB has no publisher type column; the only publisher is `MockGBPPublisher`, so the UI labels it `Mock GBP` (`PUBLISHER_LABEL`).

## Files
`web/src/features/approvals/PublishingHistoryTable.tsx` (new), `ResponsesPage.tsx` (tabs), `responseSelectors.ts` (`filterPublishingHistory`, `HISTORY_FILTERS`, `PUBLISHER_LABEL`, `MOCK_PUBLISH_NOTICE`), `useResponseAction.ts` (refetch after publish).

## Tests
- `responseSelectors.test.ts` (+3): only attempts, ordering, Published/Failed filters, empty.
- `PublishingHistory.test.tsx` (7): queue stays default, exact notice and attempt-only rows, Published (Mock) + date + Mock GBP + reply id, failed row shows `—` + error, filters, empty state, refetch after publish then the new record appears.
- `ResponseDrawer.test.tsx`: the publish tests now simulate the server state after publishing, since the list is refetched (same assertions).
