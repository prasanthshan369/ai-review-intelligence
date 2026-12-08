# 14 — Fake LLM Mode vs. Live Gemini Mode

**Status:** Fake mode is **Mock** (`LLM_MODE=fake` + `RESPONSE_EMBEDDING_PROVIDER=fake`: zero tokens, zero network calls, heuristic/hash output for dev/UI testing only). Live Gemini mode (`LLM_MODE=gemini`) uses `GeminiClient` + `GeminiEmbedder` (`gemini-3.5-flash-lite` validated on 7 reviews; default `gemini-3.8-flash` hit `429` quota exhaustion and remains `Not live-tested`).

## Purpose
Lets you run the whole Agent 3 + Agent 4 flow (upload -> analysis -> generate replies -> guardrails -> human approval -> mock publish -> Excel) without spending Gemini quota.

## Execution flow
1. `.env`: `LLM_MODE=fake` sets `Settings.llm_mode` (`Literal["gemini", "fake"]`; the default is `gemini`).
2. `api/main.py::_build_review_intelligence_graph_if_configured` logs a WARNING `LLM_MODE=fake: results are mock` and builds the normal **Review Sentiment & Attribute Intelligence Agent (Agent 3)** graph around `FakeStructuredLLM`. When `LLM_MODE=gemini`, it requires a non-blank `GEMINI_API_KEY` and wraps `GeminiClient` instead.
3. Each node calls `generate_structured(prompt, model)` as usual. `core/llm/fake_client.py` reads the **prompt** to get:
   - the review text between `<review>` / `</review>`
   - `Star Rating: N/5`
   - the `Configured Attributes` lines (Node 2 only)
4. Node 1 (`ReviewAnalysis`) splits the review into clauses on punctuation and on `but` / `though` / `however`. Each clause gets a sentiment from keywords. If clauses disagree, the review is `Mixed`. If no clause has a keyword, the star rating decides: 4–5 is `Positive`, 3 is `Neutral`, 1–2 is `Negative`.
5. Node 2 (`AttributeAnalysisResult`) maps keywords to `attribute_id`. It emits an attribute only if that ID is in the configured catalog, so `valet_parking` appears only after "Spice Garden" has that custom attribute. The `evidence` is the matching clause, which is an exact substring of the review, so `evidence_check` passes without retries.
6. Unsupported response models and prompts with no `<review>` block raise `LLMResponseError`.

## Agent 4 Fake Mode (`GeneratedReply`, `MOCK_JUDGE_RESULT`, `FakeEmbedder`)
- **`GeneratedReply` mock**: `FakeStructuredLLM` builds replies from deterministic lists (`4 * 4 * 4 = 64` combinations) indexed by `sha256(prompt)`, skipping combinations whose text already appears in the prompt so regeneration loops always yield a distinct draft. Returns `response_language="en"` (English even for Tamil inputs), `contextual_relevance=0.8`, `approval_required=False`.
- **`LLMJudgeResult` mock**: Returns `MOCK_JUDGE_RESULT = LLMJudgeResult(passed=True, findings=[])`, so fake mode exercises deterministic regex guardrails and script checks while never flagging via the LLM judge.
- **`FakeEmbedder` (`RESPONSE_EMBEDDING_PROVIDER=fake`)**: Uses `sha256`-hashed bag-of-words vectors normalized to unit L2 length in `core/embeddings/fake_embedder.py` (lexical, not semantic).
- **`run_response_excel.py` vs `run_review_intelligence_excel.py`**: `run_response_excel.py` respects `LLM_MODE` and `RESPONSE_EMBEDDING_PROVIDER` via `build_response_dependencies(settings)` (so it supports full offline fake mode), whereas standalone `scripts/run_review_intelligence_excel.py` always constructs `GeminiClient`.

## Brand mapping
The Excel **Brand Name** column becomes `ReviewInput.brand_name`. `run_agent3` calls `catalog.get_attributes(category, brand_id=review.brand_name)`. `load_catalog` keys the DB custom attributes by `Brand.name`, so the Brand Name cell must match the brand name used in `/brands` exactly.

## Sample
`python -m scripts.make_ui_sample` writes `data/samples/spice_garden_ui_test.xlsx`. It has 5 rows (SG1–SG5) for "Spice Garden" in "Restaurant / Hotel" and uses the same header row as `agent3_sample_input.xlsx`.
