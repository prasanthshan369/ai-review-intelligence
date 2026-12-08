# Agent 4 — Step 7: Graph + Bulk Runner

**Status:**
- Graph, runners, dependencies factory, and judge policy: **Implemented** (unit-tested + fake pipeline test); Excel/CLI, DB/approval, API, and UI later completed in Steps 8–10 and Frontend F0–F5.
- Real Gemini end to end: validated on 7 reviews using `gemini-3.5-flash-lite` on 2026-12-08 (see [COMPLIANCE_AUDIT.md](../COMPLIANCE_AUDIT.md)); default `gemini-3.8-flash` stays **Not live-tested**.
- *(Historical Step 7 snapshot below.)*

The concepts (flow diagram, ABC Cafe example, why same-brand runs sequentially, why the judge runs last, why only the final reply is stored) are explained in [docs/explanations/21-response-graph-runner.md](../../explanations/21-response-graph-runner.md). This file covers how the step is implemented.

## 1. Purpose and responsibilities
Wire Steps 3–6 into a per-review LangGraph loop and a bulk runner (PDF FR 15, bulk generation):
- generate
- evaluate: uniqueness, rules, script, judge
- regenerate with feedback
- pick the final attempt
- decide guardrail status and approval
- store the final reply

## 2. Architecture and folders
```
core/agents/response_generator/
  graph.py         build_response_graph: context -> generate -> evaluate -> generate | finalize
  attempts.py      should_run_judge, select_final_attempt, build_final_output (pure)
  runner.py        run_response (one review), failed_output
  batch.py         run_response_batch (dup check, one embed call, brand grouping, concurrency)
  dependencies.py  ResponseDependencies, build_response_dependencies (LLM_MODE, embedder, Qdrant)
core/schemas/response.py   AttemptRecord, ResponseBatchResult (new); ResponseOutput.response_id,
                           auto_approved, low_uniqueness (new fields)
core/guardrails/outcome.py LOW_UNIQUENESS_REASON constant (shared with attempts.py)
```
This mirrors Agent 3: `graph.py` (StateGraph), `runner.py` (one review gives an output), and `batch.py` (bulk run with a semaphore and failure isolation).

## 3. Important classes and functions
| Name | Role |
|---|---|
| `build_response_graph(llm, *, checker, store, settings, now, new_response_id)` | Compiles the graph. Nodes catch only expected errors: `ContextUnavailableError`, `LLMError`, `VectorStoreError`. |
| `ResponseState` | `request`, `review_vector`, `batch`, `context`, `draft`, `attempts`, `regeneration_error`, `output`, `error` |
| `should_run_judge(*, judge_enabled, response_language)` | `judge_enabled or language != "en"` |
| `select_final_attempt(attempts)` | No fixable findings first, then `pick_best`, then the earliest |
| `build_final_output(context, attempts, *, final_index, response_id, default_auto_approve, processing_date)` | `evaluate_guardrails`, then `decide_approval`, then the detailed low-uniqueness reason, then the model flag ORed in. Returns a Success `ResponseOutput`. |
| `run_response(request, graph, *, review_vector, batch, max_attempts)` | Invokes the graph with `recursion_limit = 2*max_attempts + 5`. Returns a Success or Failed output. |
| `run_response_batch(requests, *, deps, settings)` | Rejects duplicates, then `ensure_collection`, one review-embedding call, one `BatchMemory`, brand groups under a `Semaphore(RESPONSE_CONCURRENCY)`. Keeps input order. |
| `build_response_dependencies(settings)` | `FakeStructuredLLM` or `GeminiClient` (`LLMConfigError` without a key), `build_embedder`, `ResponseVectorStore.from_settings` |
| `AttemptRecord` | attempt, reply, uniqueness, reply_findings (rules, script and judge), judge_error; `needs_regeneration` |
| `ResponseBatchResult` | results plus total, succeeded, failed, flagged, approval_required, auto_approved and low_uniqueness counts, validated against the results; `from_results` |

## 4. Input → Processing → Output
- **Input:** `list[ResponseRequest]` (review, Agent 3 output, brand voice), `ResponseDependencies`, `Settings`
- **Processing** (per review): context, then up to `RESPONSE_MAX_ATTEMPTS` × (generate, evaluate), then finalize and remember. The judge runs only on otherwise-clean drafts, and always for non-English drafts.
- **Output:** `ResponseBatchResult`. Each row is a `ResponseOutput`:
  - **Success:** `response_id`, reply, uniqueness, attempts, guardrail status and findings, approval required and reasons, approval status (Pending, or Approved when auto-approved), `low_uniqueness`
  - **Failed:** `error_details`, nothing stored

## 5. Example
ABC Cafe "Good Staff", attempt 1: "Thank you for the lovely visit to our cafe today buddy", which is 0.92 similar to the stored "…today friend".
- **Feedback:** "Your draft is too similar (similarity 0.92, limit 0.85)…".
- **Attempt 2:** "Our team loved hearing that the staff made your evening special." It is unique, the rules are clean, and the judge passes.
- **Output:** Success, attempts=2, Passed, Pending, `approval_required=False`.
- **Stored:** one Qdrant point with the attempt 2 text.

If all 3 attempts stay above 0.85:
- the lowest-similarity attempt is kept
- `low_uniqueness=True`, `approval_required=True`
- the reason reads "Low uniqueness: similarity 0.92 exceeds threshold 0.85 after 3 attempts"

## 6. Design decisions
- **Step 7 brief item 1a:** you chose to keep the existing `check_reply_script` / `Unexpected Script` (commit `3d44536`) instead of adding `LanguageMismatch`. The 1a test cases are covered in `test_reply_script_check.py`. The graph calls it through `check_reply(..., reply_language=...)`.
- **A failed regeneration keeps the earlier attempts.** This goes beyond the brief, which said "generation LLMError → Failed". That still applies to the first attempt. On a retry, the earlier draft is kept and finalized; it is already problematic, so it requires approval. Throwing away a usable draft because a retry hit a rate limit would waste the first call.
- **Auto-approved rows are stored as Pending in Qdrant.** `remember()` is Pending-only (D4), and the Qdrant status sync belongs to the Step 9 approval workflow.
- **The `batch.py` and `runner.py` split** follows Agent 3. The `graph` parameter of `run_response_batch` lets callers reuse a compiled graph.

## 7. Configuration and dependencies
These settings are used (all from Step 1, no new ones):
- `RESPONSE_MAX_ATTEMPTS`
- `RESPONSE_LLM_JUDGE_ENABLED`
- `RESPONSE_CONCURRENCY`
- `RESPONSE_GENERATION_TEMPERATURE`
- `RESPONSE_EXAMPLES_TOP_K`
- `RESPONSE_SIMILARITY_THRESHOLD`
- `RESPONSE_AUTO_APPROVE_POSITIVE`
- `LLM_MODE`
- `RESPONSE_EMBEDDING_PROVIDER`
- `RESPONSE_QDRANT_*`

No new dependencies: LangGraph was already used by Agent 3.

## 8. Test results (actual)
| File | Result |
|---|---|
| `tests/unit/test_response_graph.py` | **15 passed**. Covers:<br>• unique on the first try (1 attempt, stored)<br>• too similar, then regenerate, then accept<br>• refund promise regenerated, with the judge skipped on the bad draft<br>• still similar after 3 attempts: best kept, low uniqueness, approval required, detailed reason<br>• a safe attempt preferred over a more unique unsafe one<br>• judge error requires approval<br>• a judge finding causes regeneration<br>• the judge runs for a Tamil reply even when disabled, not for English<br>• Tamil with Bengali letters regenerated<br>• the model's approval flag ORed in<br>• failed Agent 3: no LLM call, no Qdrant write<br>• first-attempt generation error: Failed, nothing stored<br>• failed retry keeps the earlier draft<br>• only the final reply stored, once<br>• auto-approve only Positive, Passed and brand-allowed |
| `tests/unit/test_response_runner.py` | **9 passed**. Covers:<br>• duplicate IDs rejected<br>• empty batch<br>• one embed call for 4 reviews, with input order kept<br>• the second same-brand "Good" sees the first and regenerates<br>• same brand sequential (max 1 in flight), two brands concurrent (2 in flight)<br>• concurrency cap<br>• embedding failure fails all rows with no LLM call<br>• counts (success, failed, flagged, approval)<br>• fake-mode dependencies need no key |
| `tests/unit/test_response_attempts.py` | **10 passed**: `should_run_judge` matrix, `select_final_attempt` ordering |
| `tests/unit/test_response_schemas.py` | 60 passed. The Success fixture gained `response_id`, now required on Success. |
| `tests/integration/test_response_pipeline_fake.py` | **1 passed**. PDF §A five reviews give 5 Success rows with distinct replies, uniqueness scores and Pending status. The bank review gives Flagged with approval required (fake mode). |

Supporting files: `tests/unit/response_helpers.py` (scripted LLM, counting embedder, builders).

- `pytest -q`: **624 passed, 23 deselected** (includes 1 new 1a case in `test_reply_script_check.py`: English reply with Tamil letters is flagged)
- `mypy core`: no issues in 68 source files
- `ruff check .`: all checks passed
- No live Gemini call was made in this step.

## 9. Known limitations and pending items
- **Not live-tested:** the full pipeline with real Gemini, and Qdrant server mode.
- **Auto-approved replies stay Pending in Qdrant**, so they are not used as approved examples until Step 9 syncs approval status.
- **Fake mode is not semantic:** its similarity scores are not meaningful (`FakeEmbedder` plus mock replies).
- **No persistence or Excel output yet:** results exist only in memory (Steps 8–9).
- **Concurrency:** a single large brand runs fully sequentially, which is the price of order-dependent in-batch uniqueness.

## 10. Next step
**Step 8 — Excel + CLI:** write the PDF's 11 Agent 4 output columns from `ResponseBatchResult`, and add a CLI that runs Agent 3 output into Agent 4.
