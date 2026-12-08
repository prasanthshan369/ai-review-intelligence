# Frontend Step 3: App Shell, Routing, Server State & Error Flow

Date: 2026-12-07 (updated 2026-12-08). Status: implemented (`AppLayout`, `HealthBadge` live-wired to `GET /health`, `UploadPage`, `ResultsPage`, `ResponsesPage`, and `BrandSettingsPage` are all implemented; GBP publishing in UI is **Mock**).

## Route Map (`web/src/app/router.tsx`)

Uses React Router v8 data mode (`createBrowserRouter` from `react-router` + `RouterProvider` from `react-router/dom`) with `<AppLayout />` as the shared shell:

| Path | Component | Purpose / Status |
|---|---|---|
| `/` | `UploadPage` (`features/upload/`) | Excel upload, sample download (`HowItWorks`), & polling (`?job=<id>`) — **Implemented** |
| `/results/:jobId` | `ResultsPage` (`features/results/`) | Batch results, charts, table, Excel download & **Generate replies** CTA — **Implemented** |
| `/responses` | `ResponsesPage` (`features/approvals/`) | Agent 4 dashboard tiles, approval queue, detail drawer & Mock GBP history (see [frontend-08-approvals-ui.md](frontend-08-approvals-ui.md)) — **Implemented** (publishing **Mock**) |
| `/brands` | `BrandSettingsPage` (`features/brands/`) | Brand attribute catalog & custom attributes — **Implemented** |
| `*` | `NotFoundPage` (`app/`) | Fallback for unknown paths |
| Route errors | `RouteErrorPage` (`app/`) | `errorElement` on both the layout and child route group |

## Where Server State Lives

- **TanStack Query cache (`app/providers.tsx`)**: All HTTP responses and polling (such as `HealthBadge` polling `getHealth()` every `30s`) live in one `QueryClient` configured with `refetchOnWindowFocus: false` and `retry` disabled on `4xx` responses (max `1` retry on `5xx` or network errors).
- **URL state**: Active job identifiers live in the URL (`/?job=<id>` for upload polling and `/results/:jobId` for results) so browser refreshes preserve context without Redux or duplicate global client stores.

## Error Flow

```mermaid
flowchart LR
  AX["Axios error / Blob / network timeout"] --> REQ["request() in shared/api/client.ts"]
  REQ --> MAP["toApiError() in shared/api/errors.ts"]
  MAP --> ERR["ApiError { status?, message, rowErrors? }"]
  ERR --> TQ["TanStack Query error (Register.defaultError = ApiError)"]
  ERR --> RE["React Router errorElement (RouteErrorPage)"]
  TQ --> HB["HealthBadge (red status badge)"]
  TQ --> UI["ErrorMessage / RetryableError (shared/ui/)"]
  RE --> UI
```

1. Every endpoint helper in `shared/api/` (`health.ts`, `reviewIntelligence.ts`, `responses.ts`, `brands.ts`) runs inside `request()`, which catches any thrown error and rethrows `await toApiError(err)`.
2. `toApiError()` normalizes `Blob` JSON payloads, string/array/Excel-422 FastAPI `detail` shapes, network/timeout errors (`"Backend not reachable"`), and status defaults (`400`, `404`, `409`, `413`, `415`, `422`, `5xx`) into `ApiError`.
3. `declare module '@tanstack/react-query'` in `shared/api/errors.ts` registers `ApiError` as `Register['defaultError']`, so `QueryClient` retry logic and `useQuery` error fields are typed as `ApiError` everywhere without per-hook generic overrides (`RetryableError` wraps `ErrorMessage` for retryable poll/results errors).
