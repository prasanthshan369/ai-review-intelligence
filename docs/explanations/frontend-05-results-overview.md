# Frontend Step 5: Results Overview, Selectors & Theme-Aware Charts

Date: 2026-12-07. Status: implemented (`npm run lint`, `npm run typecheck`, `npm test`, `npm run build`, and raw-palette grep pass; browser + live FastAPI run not executed in this step).

## Data Flow (`status` -> `results`)

```mermaid
flowchart TD
  P["ResultsPage (/results/:jobId)"] --> S["useJobStatus(jobId) -> GET /review-intelligence/jobs/{id}"]
  S -->|pending / running| JC["JobStatusCard (polls every 2s)"]
  S -->|failed / 404 / 422| JC
  S -->|status === 'completed'| R["useJobResults(jobId, true) -> GET /review-intelligence/jobs/{id}/results"]
  R --> UI["SummaryCards + SentimentDonut | AttributeBars + RecurringLists"]
```

1. `ResultsPage` always runs `useJobStatus(jobId)` first and enables `useJobResults(jobId, isCompleted)` (`reviewIntelligenceKeys.results(jobId)`) **only** when `status === "completed"`.
2. Calling `/review-intelligence/jobs/{id}/results` while a job is `pending`, `running`, or `failed` would trigger `409 Conflict` from FastAPI, so gating on `status === "completed"` avoids premature `409` responses.
3. While `pending` or `running`, `ResultsPage` renders `JobStatusCard` (sharing the `reviewIntelligenceKeys.job(jobId)` TanStack Query cache with zero duplicate requests) until completion flips `isCompleted` to `true`; retryable `5xx`/network failures render `RetryableError`, and `failed` jobs display `job.error` in `JobStatusCard`.

## Selector Rules (`web/src/features/results/selectors.ts`)

All selectors are pure functions that return empty defaults on `null`/`undefined`/unknown inputs and never throw:

| Selector | Rule |
|---|---|
| `sentimentCounts(results)` | Counts `Positive`, `Negative`, `Neutral`, `Mixed`, and `succeeded` only across items where `status === "Success"` and `analysis !== null` (failed rows have `analysis: null` and are excluded). |
| `businessNames(attribute_importance)` | Extracts unique non-empty `business_name` values sorted alphabetically. |
| `topAttributes(attribute_importance, business?, limit=10)` | Filters to `business` when non-empty (returning `[]` if unknown), sorts descending by `importance`, then `mention_count`, then `attribute` name, and slices to `limit`. |
| `filterRecurringByBusiness(items, business?)` | Filters `recurring_negative` / `recurring_positive` to `business` when non-empty and sorts descending by `mention_count`, then `importance`. |

## Why Chart Colours Are Read from CSS Variables

- Recharts SVG attributes (`Pie` slice `fill`, `Bar` `fill`, `CartesianGrid` `stroke`, axis tick `fill`) require resolved CSS color strings rather than Tailwind utility classes.
- `useChartColors()` (`web/src/features/results/useChartColors.ts`) reads `--positive`, `--negative`, `--neutral`, `--mixed`, `--border`, and `--text-muted` from `getComputedStyle(document.documentElement)`.
- `ThemeProvider` toggles `.dark` on `<html>` inside `useLayoutEffect`, and `useChartColors` subscribes to `resolvedTheme` from `useTheme()` and refreshes colors via `requestAnimationFrame` so both light and dark charts stay WCAG-AA compliant without duplicating hex constants in TypeScript.
