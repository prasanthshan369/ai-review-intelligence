# Frontend Step 8: Approval Queue, Detail Drawer & Publishing History

**Status:** Implemented (`web/src/features/approvals/`, `web/src/features/upload/HowItWorks.tsx`, `web/src/shared/api/responses.ts`). Browser-checked once in fake mode (`LLM_MODE=fake`); GBP publishing is **Mock** (`MockGBPPublisher`); live Gemini via the UI is **Not live-tested**.

Engineering details for each frontend increment live in [FRONTEND_00](../implementation/agent4/FRONTEND_00_NAMING_API.md) through [FRONTEND_05](../implementation/agent4/FRONTEND_05_UI_POLISH.md).

## End-to-End Approval Flow

```mermaid
flowchart TD
  RES["ResultsPage (/results/:jobId)"] -->|"Generate replies CTA -> POST /response/jobs"| RESP["ResponsesPage (/responses?job=id)"]
  RESP -->|"Poll every 2s while pending/running"| JOB["GET /response/jobs/{id}"]
  JOB -->|"status === 'completed'"| LIST["GET /response/responses?limit=500"]
  LIST --> TILES["ResponseSummaryCards (5 clickable filters)"]
  LIST --> TAB1["ApprovalQueueTable (Pending / Flagged / Approved / Rejected / All)"]
  LIST --> TAB2["PublishingHistoryTable (Published Mock / Failed)"]
  TAB1 --> DRW["ResponseDrawer (Inspect, Edit+Re-check, Approve, Reject, Publish Mock)"]
  TAB2 --> DRW
```

## Key Pages & Capabilities

1. **Handoff from Analysis (`GenerateRepliesButton.tsx`)**: On any completed `/results/:jobId` page, **Generate replies** is the primary action (`Download Excel` is secondary). It calls `POST /response/jobs`, reusing stored Agent 3 analysis, and navigates to `/responses?job=<id>`.
2. **Actionable Summary Tiles (`ResponseSummaryCards.tsx`)**: Five clickable tiles (`Pending approval`, `Flagged`, `Approved`, `Published (Mock)`, `Failed`) plus a `<total> responses · <N> rejected` summary line switch the active tab/filter directly. Client-side filtering allows filtering by `Flagged` (`guardrail_status`, not an approval status) over the fetched list (`limit=500`).
3. **Approval Queue & Attention Cues (`ApprovalQueueTable.tsx`, `approvalQueueColumns.tsx`)**: Defaults to `Pending`, sorts cleanly, shows the generated draft alongside the customer review, and flags `Pending` rows that have guardrail issues or low uniqueness with an explicit warning badge (`attentionReason`).
4. **Detail Drawer & Safe Editing (`ResponseDrawer.tsx`, `guidance.ts`, `actionRules.ts`)**:
   - Displays a top **What to do** guidance box tailored to the item's state.
   - Separates guardrail findings (yellow) from neutral approval reasons and displays `Uniqueness Score`, `Max Similarity` vs threshold, `Language`, `Attempts`, and `Contextual Relevance`.
   - **Edit & approve** sends `PATCH /response/responses/{id}` (`1..4096` chars), re-running backend regex guardrails + uniqueness checks and resetting the reply to `Pending` before explicit approval.
   - **Publish (Mock)** enables only when `Approved` and unpublished (disabled buttons show `publishBlockedReason` underneath).
5. **Publishing History Tab (`PublishingHistoryTable.tsx`)**: Lists only rows with a publish attempt (`Published (Mock)` or `Failed`), sorted newest first with undated failures (`—`) showing `error_details`, under an explicit demo notice that nothing reaches Google.

## UI Scope Notes

- **Brand Voices**: Configuring `BrandVoice` (`tone`, templates, thresholds) works via `PUT /response/brand-voices` in FastAPI or `--brand-config` in the CLI; `/brands` currently manages custom attributes only.
- **No Authentication**: Because the API has no auth/RBAC layer, anyone with access to `/responses` can approve, edit, reject, or mock-publish replies.

