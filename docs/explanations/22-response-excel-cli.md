# 22 — Agent 4 Excel output + CLI

**Status:** Excel output, brand config loader, Agent 3 → Agent 4 pipeline and CLI are **Implemented** (fake mode tested). Real Gemini end to end is **Not live-tested**.

## One command, both agents
ProManage uploads one Excel file and downloads one Excel file. Agent 4 needs Agent 3's analysis (sentiment, aspects, intent), so the CLI runs both:

```
read_reviews_excel  →  run_agent3_batch  →  build_response_requests  →  run_response_batch  →  write_response_excel
   (9 PDF columns)       (Agent 3)            (review + analysis + brand voice)   (Agent 4)          (11 PDF columns)
```

`core/agents/response_generator/pipeline.py:run_review_response_pipeline` does the middle three steps. A review whose Agent 3 analysis failed is still passed to Agent 4, which marks it Failed with `Agent 3 analysis failed: ...`, so every input row has an output row. The DB/API step will reuse stored Agent 3 results instead of re-running Agent 3.

## Input
The existing `read_reviews_excel` already maps the PDF Agent 4 input columns (Review ID, GBP Location ID, Business Name, Brand Name, Business Category, Review Text, Star Rating, Reviewer Name, Review Date). Reviewer Name and Review Date are optional; Business Description is an extra optional Agent 3 column and is accepted too. Invalid rows are reported and appended to the output (see below).

## Output sheet 1: "Review Responses" (exact PDF columns)
| PDF column | Source field |
|---|---|
| Review ID | `ResponseOutput.review_id` |
| Business Name | `business_name` |
| Review Sentiment | `review_sentiment` (Agent 3), blank when Agent 3 failed |
| Generated Response | `reply.generated_response`, blank on failure |
| Response Uniqueness Score | `uniqueness.uniqueness_score` (1 − max similarity, 4 decimals) |
| Language | `reply.response_language` |
| Guardrail Status | `guardrail_status` (Passed / Flagged) |
| Approval Status | `approval_status` (Pending / Approved / Rejected) |
| Publishing Status | `publishing_status` (Pending / Published / Failed) |
| Published Date | `published_at` as `YYYY-MM-DD HH:MM` UTC, blank until published |
| Error Details | `error_details` (failures only) |

Invalid input rows are appended after the processed rows with only Review ID (when readable) and `Error Details = "Invalid input row N: <reason>"`.

## Output sheet 2: "Review Notes" (extra, not a PDF column set)
Shows the reviewer why a reply looks the way it does: Review ID, Response ID, Attempts, Max Similarity, Store Max Similarity, Store Check Skipped, Low Uniqueness, Guardrail Findings (`Category (rule|llm): reason`), Approval Required, Manual Review Reasons, Auto Approved.

String cells are forced to literal text, so a reply like `=HYPERLINK(...)` never becomes a formula (same helper as Agent 3, now in `core/excel/sheets.py`). Tamil and other Unicode text is written as-is.

## Brand config
`--brand-config data/samples/brand_voices.json`, keyed by brand name:
```json
{"ABC Cafe": {"tone": "warm, friendly and genuine", "avoid_phrases": ["valued customer"],
              "similarity_threshold": 0.85, "auto_approve_positive": false}}
```
`brand_name` inside each object is optional; if present it must equal the key. Unknown fields or bad JSON raise `BrandConfigError` naming the file and brand. A brand missing from the file gets the default `BrandVoice` (global `RESPONSE_*` settings).

## Running
Fake mode (no API key, no network; replies and embeddings are Mock):
```bash
LLM_MODE=fake RESPONSE_EMBEDDING_PROVIDER=fake RESPONSE_QDRANT_PATH=:memory: \
  .venv/bin/python scripts/run_response_excel.py data/samples/response_sample_input.xlsx \
  data/output/response_output.xlsx --brand-config data/samples/brand_voices.json
```
Options: `--agent3-output PATH` also writes the Agent 3 workbook (no extra LLM calls); `--limit N` processes only the first N valid reviews.

Quota note for real Gemini: about 2 Agent 3 calls (review + attribute level, plus an evidence correction when needed) and 1–4 Agent 4 calls (1–3 generation attempts plus the judge) per review, plus one embedding call per batch for reviews and one per draft. Use `--limit 2` with `GEMINI_MAX_RETRIES=0 RESPONSE_CONCURRENCY=1` for a quota-safe check.

The CLI prints counts, failed review IDs and their error details. It never prints review or reply text.
