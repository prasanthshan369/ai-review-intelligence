# GBP Review Intelligence — Web Frontend (`web/`)

React 19 + TypeScript + Vite dashboard for both assessment agents:
- **Review Sentiment & Attribute Intelligence Agent (Agent 3)**
- **Review Response Intelligence Agent (Agent 4)** (with **Mock** GBP publishing)

## Routes

| Path | Page | Purpose |
|---|---|---|
| `/` | `UploadPage` | Unified drag-and-drop `.xlsx` upload (raw reviews & Agent 3 v2 exports, max 5 MB), **How it works** 3-step guide + downloadable sample (`GET /response/template`, backed by `data/samples/response_sample_input.xlsx`), skipped-row table, and `?job=<id>` status polling |
| `/results` | `ResultsIndexPage` | Lists recent Agent 3 analysis jobs and opens `/results/:jobId` |
| `/results/:jobId` | `ResultsPage` | KPI cards, sentiment donut, business-filterable stacked attribute bars, recurring themes, searchable review table, verbatim `<mark>` + `Not mentioned` drawer (`EvidenceDrawer`), `.xlsx` download, and primary **Generate replies** CTA |
| `/responses` | `ResponsesPage` | Agent 4 summary tiles, **Approval queue** (`Pending` / `Flagged` / `Approved` / `Rejected` / `All`), detail drawer (`Edit & approve`, `Approve`, `Reject`, `Publish (Mock)`), **Publishing history** tab with demo banner, and `.xlsx` download |
| `/brands` | `BrandSettingsPage` | Brand dropdown (existing brands + **+ New brand**), indented attribute hierarchy tree, custom attribute creation, and `BrandVoice` editor (`features/brands/voice/`) |

## Commands

```bash
cd web
npm ci            # Install dependencies
npm run gen:api   # Regenerate openapi.json + src/shared/api/schema.d.ts via ../.venv/bin/python
npm run dev       # Start Vite dev server on http://localhost:5173 (proxies /api/* -> localhost:8000)
npm run lint      # ESLint
npm run typecheck # TypeScript check (tsc -b --noEmit)
npm test          # Vitest suite (32 files, 168 tests)
npm run build     # Production bundle (dist/)
```

## Architecture Conventions

- **API & Types**: All API calls go through `src/shared/api/` (`client.ts`, `errors.ts`, `reviewIntelligence.ts`, `responses.ts`, `brands.ts`, `health.ts`) typed from `schema.d.ts` (never hand-written).
- **Theme Tokens**: Semantic CSS variables in `src/index.css` drive light/dark mode and Recharts colors (`useChartColors.ts`); the saved choice is restored from localStorage and first visits default to dark; raw palette classes (`bg-white`, `text-gray-*`, etc.) are prohibited.
- **State**: TanStack Query owns server data and 2-second job polling; URL query/params (`?job=`, `:jobId`) persist context across refreshes.

See [docs/frontend-demo-checklist.md](../docs/frontend-demo-checklist.md) and [docs/submission/PROJECT_TECHNICAL_DOCUMENTATION.md](../docs/submission/PROJECT_TECHNICAL_DOCUMENTATION.md) for frontend verification steps and technical details.
