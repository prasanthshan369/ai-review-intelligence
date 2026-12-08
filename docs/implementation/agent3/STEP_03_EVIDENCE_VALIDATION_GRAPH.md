# Agent 3 — Step 3: Evidence Validation & LangGraph Orchestration

**Status:**
- Deterministic evidence validator (`core/validation/evidence.py`), bounded correction node (`validate_and_correct`), LangGraph `build_review_intelligence_graph`, and single-review `run_agent3`: **Implemented** (unit-tested).
- End-to-end live pipeline test (`test_review_intelligence_live.py`): `Not live-tested` on default `gemini-3.8-flash` (7-review sample batch ran once via CLI on `gemini-3.5-flash-lite` on 2026-12-08).

Concept walkthroughs live in [docs/explanations/08-evidence-validator.md](../../explanations/08-evidence-validator.md) and [docs/explanations/09-agent3-graph.md](../../explanations/09-agent3-graph.md). This document covers implementation details.

---

## 1. Purpose and Responsibilities

Prevent attribute hallucination and isolate per-review LLM failures cleanly inside a 3-node LangGraph workflow:
- Verify deterministically that every extracted `AttributeSentiment.evidence` quote exists verbatim in the customer's review text.
- Re-prompt Node 2 cleanly up to `EVIDENCE_CORRECTION_RETRIES` times for failing `attribute_id`s only.
- Drop persistently ungrounded or omitted attributes without aborting the review ("drop-not-fail").
- Compile the single-review `StateGraph` (`review_level -> attribute_level -> evidence_check`) with explicit conditional error short-circuiting and PII/review redaction.

---

## 2. Architecture and Folders

```text
core/
  validation/
    evidence.py      normalize_for_match(), check_evidence(), check_all(), EvidenceStatus, EvidenceCheck
  agents/review_intelligence/
    nodes/
      evidence_check.py   validate_and_correct(), EvidenceOutcome
    graph.py              Agent3State, ReviewIntelligenceGraph, build_review_intelligence_graph(),
                          _format_llm_error()
    runner.py             run_agent3(), _collect_improvement_areas()
```

---

## 3. Important Classes and Functions

| Name | Kind | Role |
|---|---|---|
| `normalize_for_match(text)` | Pure function | `unicodedata.normalize("NFC", text)` -> collapse whitespace runs -> strip -> `casefold()`. Preserves Tamil/Devanagari code points reliably while normalizing composed/decomposed Unicode. |
| `check_evidence(review_text, attribute)` | Pure function | Strips outer quotes (`"'`“”‘’`), checks blank -> `Missing`, checks normalized substring *before* ellipsis -> `Valid`, else `"truncated"` (`...`/`…`) or `"not found in review"` -> `Invalid`. |
| `validate_and_correct(...)` | Node 3 (`async`) | Partition initial attributes -> zero LLM calls if all pass -> else up to `max_corrections` retries via `analyze_attributes(..., correction_note=...)`. Previously valid attributes never get overwritten. Attributes omitted during correction move immediately into `dropped` (`reason="omitted on correction"`). Catches `LLMError` on retry cleanly without crashing. |
| `build_review_intelligence_graph(llm, ...)` | Graph builder | Compiles `StateGraph(Agent3State)` with `review_level -> attribute_level -> evidence_check -> END` and conditional short-circuiting to `END` when `state["error"]` is set. |
| `_format_llm_error(exc, review_text)` | Error sanitizer | Produces `<ErrorType>: <message>`, strips echoed raw/whitespace-collapsed `review_text` to `[REDACTED]`, and keeps only the safe prefix of `LLMResponseError`. |
| `run_agent3(review, catalog, graph)` | Single runner | Resolves category (`catalog.resolve_category`) and brand-scoped attributes, runs `graph.ainvoke`, builds `Agent3Output` (`RowStatus.Success` or `RowStatus.Failed`), and dedupes `recommended_improvement_areas` from `Negative`/`Mixed` attributes in order. |

---

## 4. State Flow & Failure Contract

```text
START ─▶ review_level ─┬─(error)──────────────────────▶ END  (Agent3Output status=Failed)
                       └─(ok)─▶ attribute_level ─┬─(error)──▶ END  (Agent3Output status=Failed)
                                                 └─(ok)─────▶ evidence_check ─▶ END (Success)
```

- **Expected `LLMError`**: caught inside `review_level_node` and `attribute_level_node` (producing `RowStatus.Failed`, zero attributes). Inside `evidence_check_node`, retry `LLMError` keeps previously valid attributes, marks unresolved ones `"correction failed: <ErrorType>"`, and returns `RowStatus.Success` with `evidence_issues`.
- **Unexpected exceptions** (`TypeError`, `RuntimeError`, etc.): **not** caught by nodes so programming bugs raise loudly during tests/single runs (caught later at the batch row boundary in Step 4).

---

## 5. Concrete Example (`R103` Tamil + Retry)

- Input (`R103`): `"சாப்பாடு ரொம்ப நல்லா இருந்துச்சு, ஆனா பில் ரொம்ப அதிகம்"`
- If Node 2 paraphrases `pricing.evidence = "the bill was too high"` instead of copying Tamil verbatim:
  1. `check_all` flags `pricing` as `Invalid (not found in review)` while keeping valid `food_quality` (`"சாப்பாடு ரொம்ப நல்லா இருந்துச்சு"`).
  2. `validate_and_correct` sends `correction_note` naming only `pricing` to `analyze_attributes`.
  3. If Node 2 returns `"பில் ரொம்ப அதிகம்"`, it passes `Valid`; if still invalid or omitted, `pricing` moves into `evidence_issues` (e.g. `"pricing: Invalid (not found in review)"`) and `R103` still completes as `RowStatus.Success`.

---

## 6. Verification & Tests

Offline tests collected and passing in `pytest -q`:
- `tests/unit/test_evidence.py` (10 tests): exact match, whitespace/case folding, surrounding quote stripping, literal `...` in review passes, truncated quote without review ellipsis fails, blank -> `Missing`, Tamil NFC equivalence, paraphrased/negated mismatch fails.
- `tests/unit/test_evidence_check_node.py` (10 tests): zero LLM calls when all pass, partial fix keeps earlier valid attributes untouched, omit-on-correction stops further retries, `LLMError` on correction degrades safely, negative `max_corrections` rejected.
- `tests/unit/test_review_intelligence_graph.py` (9 tests): end-to-end success path, ordered improvement-area dedupe, Node 1 `LLMError` skips Node 2/Node 3, Node 2 `LLMError` skips Node 3, dropped evidence fills `evidence_issues`, programming bugs raise loudly, brand custom attribute isolation (`brand_a` vs `brand_b`), unknown category succeeds, error/log messages redact review text and PII.

**Next step:** [Step 4 — Batch Runner, Aggregation & Excel CLI](STEP_04_BATCH_AGGREGATION_EXCEL_CLI.md)

