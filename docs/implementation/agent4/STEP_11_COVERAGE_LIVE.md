# Agent 4 — Step 11: coverage, docs, live check (and Steps 8–11 report)

**Status:** Agent 4 **Implemented** end to end. GBP review import (`MockGBPReviewSource`) and GBP publishing (`MockGBPPublisher`) are **Mock**. Approval UI **Implemented** later in Frontend F0–F5 (`FRONTEND_00`..`FRONTEND_05`). Live Gemini: validated on a 2-review CLI run here and later on a 7-review run using `gemini-3.5-flash-lite` ([COMPLIANCE_AUDIT.md](../COMPLIANCE_AUDIT.md)); default `gemini-3.8-flash` and full 12-review live batches remain `Not live-tested`.
*(Historical Step 11 snapshot below.)*

## 1. What
- `docs/response-requirements-coverage.md`: every PDF section 4 item (FR1–15, input/output Excel, A, B.1–B.10, C, D) mapped to code and a proving test (all test references checked to exist).
- README (status, Agent 4 endpoints, run commands), AGENTS.md (status, `/response/` prefix, new modules, `jobs.type="response"`), `docs/03-architecture.md` implementation notes.
- `docs/explanations/23-response-approval-api.md`.
- Live check and one fix from it (below).

## 2. Live run (quota-safe)
```
LLM_MODE=gemini RESPONSE_EMBEDDING_PROVIDER=gemini RESPONSE_QDRANT_PATH=:memory: GEMINI_MAX_RETRIES=0 \
RESPONSE_CONCURRENCY=1 REVIEW_INTELLIGENCE_CONCURRENCY=1 \
.venv/bin/python scripts/run_response_excel.py data/samples/response_sample_input.xlsx \
  data/output/response_live.xlsx --brand-config data/samples/brand_voices.json --limit 2
```
Model `gemini-3.5-flash-lite` (from `.env`), embeddings `gemini-embedding-2`. Qdrant in memory (nothing written to disk).

| Run | Result |
|---|---|
| 1 | R201 Success but **Flagged**: the LLM judge said the reply "invents the name 'Priya'". Priya is the reviewer's first name, which the generator is allowed to use, but the judge prompt did not include it. R202 Failed: Agent 3 got HTTP 503 from Gemini (upstream, retries off). |
| Fix | `prompts/guardrail_judge.py`: judge prompt now carries `Reviewer First Name` and a rule that using it is not an invented fact. Test `test_prompt_gives_reviewer_first_name_so_it_is_not_flagged_as_invented`. |
| 2 | `total=2, succeeded=2, failed=0, flagged=0, approval_required=1, low_uniqueness=1`. R201 Passed in 1 attempt. R202 ("Excellent") stayed 0.89 similar to R201's reply after 3 attempts (threshold 0.85), so it was kept and routed to approval as low uniqueness. |

Observation (not acted on): with real embeddings, short positive replies for the same store sit near 0.85–0.9 similarity. The threshold is configurable per brand; tuning it is a product decision.

## 3. Final checks
- `pytest -q`: 704 passed, 32 deselected.
- `pytest -m db -q` (local PostgreSQL `gbp_review_intelligence_test`): 19 passed.
- `mypy core`: Success, 76 source files. `mypy api`: Success, 23 source files.
- `ruff check .`: All checks passed.

## 4. Steps 8–11 in one view
| Step | Delivered | Doc |
|---|---|---|
| 8 | 11-column PDF output sheet + notes sheet, brand voice JSON, Agent 3 → Agent 4 pipeline, CLI, sample input (9 PDF columns) | `STEP_08_EXCEL_CLI.md`, explanation 22 |
| 9 | Migration 0002 (`responses`, `brand_voices`), repository, approval transitions, Qdrant status sync, Mock GBP publisher | `STEP_09_APPROVAL_DB_PUBLISH.md` |
| 10 | 11 `/response/` endpoints, runtime lifecycle, error mapping, OpenAPI | `STEP_10_API_ROUTES.md`, explanation 23 |
| 11 | Coverage doc, README/AGENTS/architecture, live check + judge fix | this file |

## 5. Remaining External / Live Gaps
- Real GBP publishing and GBP review import (only **Mock** adapters exist; no Google GBP API access).
- Auth / reviewer identity.
- Live run of the full 12-review sample and of the default `gemini-3.8-flash` (blocked by quota `429`).
- *(Note: Approval UI screens in `web/` were subsequently implemented in [FRONTEND_00](FRONTEND_00_NAMING_API.md)–[FRONTEND_05](FRONTEND_05_UI_POLISH.md); Mock GBP review import was added in `/response/gbp/`.)*
