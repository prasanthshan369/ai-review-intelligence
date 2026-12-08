# Agent 4 Frontend — F0: naming follow-up + API client

**Status:** Implemented.

- `web/src/shared/api/agent3.ts` → `reviewIntelligence.ts` (+ test) was already done before this step; paths are `/review-intelligence/...` and the download fallback is `review_intelligence_<id>.xlsx` (checked, `reviewIntelligence.test.ts`).
- UI labels: upload text and results subtitle now say "Review Sentiment & Attribute Intelligence Agent". `Agent3Output` stays as the type name because it is the backend schema name (frozen contract).
- `npm run gen:api` re-run after the backend `/response/` routes were final → `src/shared/api/schema.d.ts` regenerated (no hand-written API types).
- New `src/shared/api/responses.ts`: `createResponseJob`, `getResponseJob`, `listResponses` (limit 500), `approveResponse`, `rejectResponse`, `editResponse`, `publishResponse`, `downloadResponseExcel`; types added to `types.ts`; `responseKeys` in `queryKeys.ts`.
- `src/shared/utils/saveBlob.ts`: the browser-download code shared by the Agent 3 and Agent 4 Excel buttons (Agent 3 behaviour unchanged).
- Tests: `shared/api/responses.test.ts` (5): job start body, list params, action URLs (encoded ids, trimmed reject reason), 409 → readable `ApiError`, Excel fallback filename.
