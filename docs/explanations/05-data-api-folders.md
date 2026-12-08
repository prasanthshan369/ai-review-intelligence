# Part 5: DB tables, API, folders

## Example: ABC Clinic, Chennai store, review R101

| Where | What is stored |
| --- | --- |
| brands | brand metadata (Agent 4 voice settings live separately in `brand_voices`) |
| brand_attributes | custom attribute definitions per brand and category |
| stores | Chennai branch (brand_id, GBP location id) |
| reviews | R101 text, 3 star, date |
| review_analyses | R101 Mixed, 0.88 (= Excel Sheet 1 row) |
| attribute_sentiments | R101 has 2 rows: Staff Positive, Cleanliness Negative (= Excel Sheet 2) |
| brand_voices | Agent 4 tone, guidelines, templates, avoid phrases, threshold override |
| responses | reply, uniqueness score, Guardrail Status, Approval Status, Publishing Status |
| jobs | bulk progress (`type`: `"agent3"` or `"response"`, total, succeeded, failed) |
| Qdrant | Pending + Approved reply vectors for uniqueness (Rejected excluded; Approved used for examples) |

## Main APIs

- Excel upload / JSON input (PDF: "Excel or API")
- Analyze job (Agent 3), respond job (Agent 4, bulk), Excel download
- Pending approvals list, approve / reject / edit
- Mock publish
- Brand settings (tone, attributes, threshold)

## Folders

- `core/` agent logic (no FastAPI, reusable)
- `api/` FastAPI + DB
- `tests/`, `data/samples/`, `docs/`
- `web/` React (`Upload & Analyse`, `Results`, `Replies & Approvals`, `Brand Settings`)

## Interview line

"Postgres keeps records and statuses, Qdrant keeps approved reply vectors. Agent logic lives in core/, separate from the API."
