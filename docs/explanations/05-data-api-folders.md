# Part 5: DB tables, API, folders

## Example: ABC Clinic, Chennai store, review R101

| Where | What is stored |
| --- | --- |
| brands | tone, uniqueness threshold (0.85), custom attributes |
| stores | Chennai branch (brand_id, GBP location id) |
| reviews | R101 text, 3 star, date |
| review_analyses | R101 Mixed, 0.88 (= Excel Sheet 1 row) |
| attribute_sentiments | R101 has 2 rows: Staff Positive, Cleanliness Negative (= Excel Sheet 2) |
| responses | reply, uniqueness score, Guardrail Status, Approval Status, Publishing Status |
| jobs | bulk progress (100 reviews: 97 done, 3 failed) |
| Qdrant | approved reply vectors + store_id, brand_id, language |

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
- `web/` React (later)

## Interview line

"Postgres keeps records and statuses, Qdrant keeps approved reply vectors. Agent logic lives in core/, separate from the API."
