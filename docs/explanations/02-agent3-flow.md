# Part 2: Agent 3 flow (review sentiment + attributes)

Date: 2026-12-07. Status: explained, waiting for user's OK.

Example: Healthcare, 5 stars, review: "Doctor was great. Waited 2 hours though, wonderful time management!"

## Steps
1. **Load attribute list**: PDF healthcare defaults (doctor expertise, waiting time, billing...) + brand custom attributes (e.g. "Pharmacy" under "Facilities").
2. **Node 1, review level**: Overall = Mixed. Notes: "wonderful time management" is sarcasm. Intent: wants shorter wait. 5 stars used only as context, not to decide sentiment.
3. **Node 2, attribute level**: Doctor Expertise = Positive, evidence "Doctor was great". Waiting Time = Negative, evidence "Waited 2 hours". Billing not mentioned -> not in output (no guessing).
4. **Validate**: JSON must match schema, and each evidence text must exist in the review. Fail -> retry once -> still fail -> drop attribute / mark row Failed.
5. **Aggregate batch**: count recurring positives/negatives per store (e.g. Waiting Time negative in 40% of reviews -> high importance, improvement area).
6. **Excel**: Sheet 1 = 1 row per review. Sheet 2 = 1 row per attribute (this review gives 2 rows).

## Why two calls, not one
PDF asks for two-level analysis. Node 1 understands the whole review first (sarcasm, intent), so Node 2 classifies attributes with that context. Easier to debug too.

## Interview line
"Agent 3 does review-level analysis first, then attribute-level, and every attribute must have evidence from the review text, so the model can't invent sentiment."
