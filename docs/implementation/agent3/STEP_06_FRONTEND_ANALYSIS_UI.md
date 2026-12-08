# Agent 3 — Step 6: Frontend Analysis UI (`web/`)

**Status:**
- App shell, semantic theme tokens, API client + error normalization, upload & polling (`/`), results overview & charts (`/results/:jobId`), searchable review table, `<mark>` evidence drawer (`EvidenceDrawer`), Excel export, and Brand Settings custom attributes (`/brands`): **Implemented**.
- Offline Vitest unit/component suite (`26` test files / `106` tests total across Agent 3 & Agent 4 UI), `eslint`, `tsc -b --noEmit`, and `vite build` pass.
- Interactive live-Gemini browser run: **Not live-tested** (`web/` verified offline/fake-mode).

UI design and state walkthroughs live in [docs/explanations/frontend-03-app-shell.md](../../explanations/frontend-03-app-shell.md) through [frontend-07-brand-settings.md](../../explanations/frontend-07-brand-settings.md).

---

## 1. Purpose and Responsibilities

Provide an accessible React 19 + TypeScript UI for the Agent 3 workflow and seamless handoff into Agent 4:
- Validate `.xlsx` uploads client-side (`<= 5 MB`), track upload progress, provide a downloadable sample workbook + 3-step `HowItWorks` guide, and persist `?job=<id>` across refreshes while polling every `2000ms`.
- Gate `/results/:jobId` requests on `status === "completed"` to avoid premature `409 Conflict` calls.
- Visualize batch KPIs (`SummaryCards`), sentiment breakdown (`SentimentDonut`), business-filterable stacked `AttributeBars`, and recurring positive/negative lists.
- Let reviewers search/filter/sort every row (`ReviewTable`) and inspect verbatim highlighted evidence + `Not mentioned` attributes (`EvidenceDrawer`), download `review_intelligence_<job_id>.xlsx`, or launch Agent 4 (`GenerateRepliesButton`).
- Manage brand custom attributes and hierarchy trees on `/brands`.

---

## 2. Architecture and Folders

```text
web/src/
  app/
    router.tsx                        Routes: /, /results/:jobId, /responses, /brands, *
    providers.tsx                     QueryClient (no retry on 4xx, max 1 retry on 5xx)
    layout/                           AppLayout.tsx, HealthBadge.tsx, ThemeToggle.tsx
    theme/                            ThemeProvider.tsx, useTheme.ts (light/dark/system)
  features/
    upload/                           UploadPage.tsx, UploadForm.tsx, HowItWorks.tsx,
                                      fileValidation.ts, useCreateExcelJob.ts
    jobs/                             JobStatusCard.tsx, useJobStatus.ts, formatJobTime.ts
    results/                          ResultsPage.tsx, SummaryCards.tsx, SentimentDonut.tsx,
                                      AttributeBars.tsx, RecurringLists.tsx, ReviewTable.tsx,
                                      EvidenceDrawer.tsx, evidenceHighlight.ts, selectors.ts,
                                      DownloadExcelButton.tsx, useChartColors.ts, useJobResults.ts
    brands/                           BrandSettingsPage.tsx, AddAttributeForm.tsx, AttributeList.tsx,
                                      attributeTree.ts, attributeValidation.ts, hooks
    approvals/GenerateRepliesButton.tsx  Primary CTA on completed ResultsPage -> Agent 4 /responses
  shared/
    api/                              client.ts, errors.ts, health.ts, reviewIntelligence.ts,
                                      brands.ts, queryKeys.ts, types.ts, schema.d.ts (generated)
    ui/                               Badge, Button, Card, ErrorMessage, RetryableError, ScrollArea
    utils/saveBlob.ts                 Shared Excel download helper
```

---

## 3. Key Implementation Rules

1. **OpenAPI Type Generation (`npm run gen:api`)**: `schema.d.ts` is generated from FastAPI OpenAPI (`scripts/export_openapi.py`); backend contract types (`Agent3Output`, `JobResultsResponse`, etc.) are never hand-written.
2. **Naming Migration & Frozen Contract Preservation**: Frontend HTTP endpoints use `/review-intelligence/...` (`shared/api/reviewIntelligence.ts` + `reviewIntelligenceKeys`), while preserving backend `Agent3Output` type naming and `jobs.type = "agent3"`.
3. **Evidence Highlighting (`evidenceHighlight.ts`)**: Mirrors backend `normalize_for_match` (NFC + collapsed whitespace + casefolding) and maps character offsets back to original text segments rendered via safe React `<mark>` nodes (no `dangerouslySetInnerHTML`); ungrounded quotes render a `"not found verbatim"` warning badge.
4. **PDF A.6 Not-Mentioned Visibility**: `EvidenceDrawer` renders `resultsQuery.data.not_mentioned_attributes[row.review_id]` under `"Not mentioned (N) · no sentiment assumed"`.
5. **Semantic Tokens Only**: CSS variables in `web/src/index.css` drive light/dark/system theming and Recharts colors (`useChartColors`), banning raw palette classes (`bg-white`, `text-gray-*`, etc.).

---

## 4. Known UI Scope Boundaries

- **Brand Settings (`/brands`)**: Edits custom attributes (`/brands/{brand_name}/attributes`) only. Brand voice settings (`GET/PUT /response/brand-voices`) exist in the FastAPI backend + CLI `--brand-config` and do not yet have a UI form.
- **No Results Job History List**: Results pages open directly via upload redirect (`?job=<id>` -> `/results/:jobId`) or bookmarked URL; no server-side past-jobs list page exists yet.

---

## 5. Verification & Tests

Observed frontend checks (`cd web/`):
- `npm run lint` (`eslint .`): passed (0 errors).
- `npm run typecheck` (`tsc -b --noEmit`): passed (0 errors).
- `npm run build` (`tsc -b && vite build`): passed (`3165` modules transformed; chunk > 500 kB warning noted).
- `npm test` (run standalone): **26 test files passed, 106 tests passed**, covering all Agent 3 features (`fileValidation`, `UploadForm`, `HowItWorks`, `useJobStatus`, `selectors`, `evidenceHighlight`, `EvidenceDrawer`, `ResultsPage`, `attributeTree`, `attributeValidation`, `AddAttributeForm`, `reviewIntelligence`, `errors`, `AppLayout`) alongside Agent 4 approval UI tests.

