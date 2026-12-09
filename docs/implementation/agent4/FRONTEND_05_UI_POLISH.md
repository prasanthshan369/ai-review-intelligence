# Frontend — F5: submission UI polish

**Status:** Implemented, frontend only. No backend, API or DB change; no new dependency. Approved items from the UI/UX audit: C1, H1–H6, M4, L1.

| Item | Change | Files |
|---|---|---|
| C1 | Short nav labels: **Upload & Analyse · Replies & Approvals · Brand Settings**. The full agent names stay as page titles. Desktop header is one row; on phones the controls sit above a horizontally scrolling nav. There is no "Review Analysis" nav item because results open from an upload (`/results/:jobId`) and there is no list page. | `app/layout/AppLayout.tsx` |
| H1 | "How it works" card under the upload form: 3 steps, required/optional columns, and a **Download sample workbook** link (initially `web/public/samples/sample_reviews.xlsx`; later unified in Step 12 to `GET /response/template` backed by `data/samples/response_sample_input.xlsx`) | `features/upload/HowItWorks.tsx`, `UploadPage.tsx` |
| H2 | "Generate replies" is the primary action on Results; Download Excel is secondary | `ResultsPage.tsx`, `GenerateRepliesButton.tsx`, `DownloadExcelButton.tsx` |
| H3 | Agent 4 summary: 5 clickable tiles (Pending approval, Flagged, Approved, Published (Mock), Failed) with a one-line hint each and no decorative pills. Total and rejected appear as a sentence. A tile opens the matching queue or history filter. | `ResponseSummaryCards.tsx`, `ResponsesPage.tsx` |
| H4 | Queue: a red warning icon marks pending rows that are flagged or too similar ("Needs attention: …"). Business is merged under the Review ID, the reply sits next to the review, and nothing is cut off at 1440 px. | `approvalQueueColumns.tsx`, `responseSelectors.ts` (`attentionReason`) |
| H5 | Drawer: a **What to do** box at the top with a plain next step for every state. Guardrail findings (yellow) are separated from the neutral "Why approval is required" list. An uniqueness explanation uses the reply's threshold. | `guidance.ts`, `ResponseDrawer.tsx` |
| H6 | Table body text raised from 12 px to 14 px in the review table, approval queue and publishing history | `reviewTableColumns.tsx`, `approvalQueueColumns.tsx`, `PublishingHistoryTable.tsx` |
| M4 | Under the actions: why Publish is disabled ("Publish becomes available after you approve the reply.", "Already published (Mock).", …) | `actionRules.ts` (`publishBlockedReason`), `ResponseDrawer.tsx` |
| L1 | Dates shown as "8 Dec 2026, 10:50" (locale, no seconds) | `responseSelectors.ts` (`formatDateTime`) |

Unchanged: the approval workflow and its rules, the edit → re-check → approve flow, the Publishing history demo notice, API calls, query keys, theme tokens and shared UI primitives.

## Tests
- New: `guidance.test.ts` (7), `AppLayout.test.tsx` (1), `HowItWorks.test.tsx` (1), tile and attention-cue tests in `ResponsesPage.test.tsx` (+2), guidance test in `ResponseDrawer.test.tsx` (+1).
- Label-only updates in existing tests:
  - Total → summary sentence, "Published" → "Published (Mock)".
  - The publish error now appears twice: in the guidance and in the publishing section.
  - Date expectations use `formatDateTime`.
- `npm test` 106 passed; `lint`, `typecheck`, `build` clean. Browser-checked (read-only) at 1440 px and 375 px.

## Light theme palette refresh (user feedback)
Only the `:root` (light) tokens in `web/src/index.css` changed; dark theme untouched.

| Token | Before | After |
|---|---|---|
| bg / surface / surface-muted | #eef2f6 / #ffffff / #e8eef5 (blue tint) | #f6f6f4 / #ffffff / #f1f1ee (neutral warm grey) |
| border | #cbd5e1 | #d6d3d1 (soft, visible) |
| text / muted | #0f172a / #3f4f66 | #1c1917 / #57534e |
| brand | #2563eb | #2f5597 (less saturated; white text 7.3:1) |
| positive·success / negative·danger / mixed·warning / neutral / info | bright green/red/amber | #1f7a4d / #b42318 / #9a5b13 / #475467 / #2f5597 |
| chart colours | saturated | #3f9a6b / #d0574c / #8a94a3 / #d49a3a |

Contrast (computed): every status colour is ≥ 4.5:1 on white and on its 12 % badge tint (lowest: positive 4.52, mixed 4.59); muted text 7.6:1.

## Final palette: ProManage colour scheme (colours only, no assets)
| Token | Light | Dark |
|---|---|---|
| bg | `#f4f6fc` | `#050d2b` |
| surface / surface-muted | `#ffffff` / `#eaeffa` | `#0a1a4f` / `#10256b` |
| border | `#d3dbef` | `#1f357d` |
| text / muted | `#0a1a4f` / `#4b5a86` | `#f2f5ff` / `#a9b6dd` |
| brand / hover / on-brand text | `#2b5be8` / `#1e46c9` / white | `#5b84ff` / `#7d9dff` / `#050d2b` |
| info (cyan accent) | `#0a6e80` | `#22d3ee` |
| positive / negative / mixed / neutral | `#1f7a4d` / `#b42318` / `#9a5b13` / `#475467` | `#4ade80` / `#f87171` / `#fbbf24` / `#cbd5e1` |

All text colours are ≥ 4.5:1 on their surfaces and 12 % badge tints (computed). The status colours are functional, because the site has none.

- Brand gradient (`#0062ff → #002764`) is used only on the Upload page "How it works" banner (`hero-gradient` utility in `index.css`); all banner text is full white (≥ 5:1 at the lightest stop).
