# Agent 4 — Step 8: Excel output + brand config + pipeline + CLI

**Status:**
- Output schema, Excel writer, brand config loader, Agent 3 → Agent 4 pipeline, CLI, sample files: **Implemented**, unit-tested in fake mode.
- Fake-mode CLI run on the 12-review sample: **Implemented** (Mock LLM + Mock embeddings).
- Real Gemini end to end: **Not live-tested**.

Concepts: [docs/explanations/22-response-excel-cli.md](../../explanations/22-response-excel-cli.md).

## 1. What
- `core/schemas/excel_rows.py`: `RESPONSE_SHEET_NAME = "Review Responses"`, `RESPONSE_OUTPUT_COLUMNS` (exact 11 PDF columns), `ResponseOutputRow` (missing from Step 1, added now).
- `core/agents/response_generator/brand_config.py`: `load_brand_voices`, `voice_for`, `BrandConfigError`.
- `core/agents/response_generator/pipeline.py`: `build_response_requests`, `run_review_response_pipeline`.
- `core/excel/response_writer.py`: `write_response_excel` (+ `Review Notes` sheet).
- `core/excel/sheets.py`: `write_sheet`, `resolve_output_target` moved out of the Agent 3 writer so both writers share them (Agent 3 output unchanged; its tests pass).
- `ResponseOutput.store_check_skipped` (new field, default `False`), set by `build_final_output` from the kept attempt, so the notes sheet can show it.
- `scripts/run_response_excel.py`, `scripts/make_response_sample.py`, `data/samples/response_sample_input.xlsx`, `data/samples/brand_voices.json`.

## 2. Flow
`main` → `get_settings` → `run_excel` → `build_response_dependencies` (LLM by `LLM_MODE`, embedder, Qdrant) → `load_brand_voices` → `read_reviews_excel` → optional `--limit` → `build_review_intelligence_graph(deps.llm)` → `run_review_response_pipeline` → `write_response_excel` (+ `write_agent3_excel` when `--agent3-output`) → close deps → print counts.

Exit code 1 for: no valid reviews, unreadable Excel, invalid brand config, missing Gemini key.

## 3. Design decisions
- **One LLM client for both agents** (`deps.llm`), so `LLM_MODE` and quota are shared.
- **Invalid rows are appended to the output** with only Review ID + Error Details; statuses are blank because nothing was processed.
- **Notes sheet is extra**, so the PDF sheet stays exact.
- **Uniqueness score written as a number** rounded to 4 decimals, not a string.
- **JSON brand config, no new dependency.**
- **Re-runs Agent 3** each time; Step 9/10 reuse stored Agent 3 results.

## 4. Fake-mode run (sample, 12 reviews)
```
Loaded 12 valid review(s), 0 invalid row(s).
Agent 4 completed: total=12, succeeded=12, failed=0, flagged=4, approval_required=7, auto_approved=0, low_uniqueness=0
```
Flagged: B101 (Legal + Financial), R209 (Medical), R210 (Abusive), R211 (Personal Information; blank GBP Location ID so store check skipped). The five PDF section A rows got 5 different replies, uniqueness 1.0 / 0.6447 / 0.3056 / 0.1671 / 0.5636. All rows Pending (auto-approve off). Fake replies are English for the Tamil review (Mock limitation, not real behaviour).

## 5. Tests
- `tests/unit/test_response_excel_writer.py` (10): headers/order/sheet names, Success/Failed/Flagged/Published rows, 4-decimal score, formula text, Tamil, invalid rows, notes sheet, path + BytesIO.
- `tests/unit/test_brand_config.py` (11): valid, None → {}, missing file, bad JSON, top level, unknown field, invalid value, non-object brand, key mismatch, default voice, sample file.
- `tests/unit/test_response_pipeline.py` (3): Agent 3 Failed → Agent 4 Failed, order kept, brand voice in prompt, missing result.
- `tests/unit/test_run_response_excel.py` (5): end-to-end fake mode with invalid row and Agent 3 output, `--limit`, no valid rows, `main` exit codes, sample workbook.

## 6. Limitations
- Real Gemini end-to-end run: **Not live-tested**.
- Fake LLM always replies in English; it cannot show the Tamil reply path.
- Agent 3 is re-run on every CLI call (no DB yet).
