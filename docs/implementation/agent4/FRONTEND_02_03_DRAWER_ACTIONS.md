# Agent 4 Frontend — F2 detail drawer + F3 approval actions

**Status:** Implemented. Publishing is **Mock** (nothing reaches Google). Browser-checked once in fake mode.

## F2 drawer (`ResponseDrawer.tsx`)
Customer review (text, stars, reviewer), sentiment badge, **Detected issues** (guardrail findings `Category (rule|llm): reason`, "Why approval is required" reasons, low-uniqueness note), generated reply (or the generation error), uniqueness score, max similarity, language, attempts, badges for approval / guardrail / Edited / Auto-approved, and **Publishing (Mock GBP)**: status, published date, mock reply id, rejection reason, publishing error. Esc and backdrop close it; focus returns to the row.

## F3 actions
| Button | Enabled when | Calls |
|---|---|---|
| Approve | Pending | `POST /approve` |
| Edit & approve | Pending, or Approved and not Published | textarea → "Save & re-check" → `PATCH`; shows "Edit saved and re-checked: guardrail Passed/Flagged…", reply is Pending again, then Approve |
| Reject | Pending, or Approved and not Published | optional reason → `POST /reject` |
| Publish (Mock) / Retry publish (Mock) | Approved and not Published | `POST /publish`; Failed shows Error Details and allows retry |

- `actionRules.ts` mirrors the backend state machine only to enable buttons; the backend stays the authority (409 detail shown with an "HTTP 409" badge, 503 shows the upstream error type).
- One mutation hook (`useResponseAction.ts`) for all actions; the item the server returns replaces the cached row (`setQueriesData`), so table, tiles and drawer update without a refetch.
- Edit is "edit, re-check, then approve" rather than one click: the backend returns edited replies to Pending, and the reviewer should see the re-check result before approving.
- Edit is limited to 1–4096 characters (backend limit), trimmed before sending.

## Browser check (fake mode, sample workbook)
Upload → Generate replies → queue (12 rows, 4 flagged) → open B101 → edit to "So sorry! We will refund you within 24 hours." → re-check flagged Refund Promise + Unauthorized Commitment → Approve → Publish (Mock) → Published with date and `mock-gbp-reply-…`. No console errors.

## Tests
`ResponseDrawer.test.tsx` (9): details, approve updates row, 409 message, edit + re-check notice, empty edit blocked, reject with reason, publish failure + retry, publish success, generation failure shows no actions. `actionRules.test.ts` (3).

## Limitations
- No auth: anyone with UI access can approve.
- Lists cap at 500 responses.
- The bundle-size warning from `vite build` (>500 kB, mostly Recharts) was already there before this work.
