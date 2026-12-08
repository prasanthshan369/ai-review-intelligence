# Part 2: Agent 3 flow (review sentiment + attributes)

Date: 2026-12-07 (concept walkthrough — **Implemented** across a 3-node LangGraph workflow: `review_level -> attribute_level -> evidence_check`).

Example: Healthcare, 5 stars, review: "Doctor was great. Waited 2 hours though, wonderful time management!"

## Steps
1. **Load attribute list**: PDF healthcare defaults (doctor expertise, waiting time, billing...) + brand custom attributes (e.g. "Pharmacy" under "Facilities").
2. **Node 1, review level**: Overall = Mixed. Notes: "wonderful time management" is sarcasm. Intent: wants shorter wait. 5 stars used only as context, not to decide sentiment.
3. **Node 2, attribute level**: Doctor Expertise = Positive, evidence "Doctor was great". Waiting Time = Negative, evidence "Waited 2 hours". Billing not mentioned -> not in output (no guessing; explicitly listed as unmentioned in the API/UI via `not_mentioned_attributes`).
4. **Validate (`evidence_check` node)**: JSON must match schema, and each evidence text must match a normalized verbatim substring in the review. Fail -> retry Node 2 up to the correction limit -> still invalid or omitted -> drop attribute into `evidence_issues` while keeping the review completed. (Only Node 1/Node 2 `LLMError`s mark the row Failed.)
5. **Aggregate batch**: count recurring positives/negatives per store (e.g. Waiting Time negative in 40% of reviews -> high importance, improvement area).
6. **Excel**: Sheet 1 = 1 row per review. Sheet 2 = 1 row per attribute (this review gives 2 rows).

## Why two calls, not one
PDF asks for two-level analysis. Node 1 understands the whole review first (sarcasm, intent), so Node 2 classifies attributes with that context. Easier to debug too.

## Interview line
"Agent 3 does review-level analysis first, then attribute-level, and every attribute must have evidence from the review text, so the model can't invent sentiment."
