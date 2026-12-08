# Agent 3 — Step 2: Taxonomy, LLM Client & Analysis Nodes

**Status:**
- Category defaults (`DEFAULT_ATTRIBUTES`), 25 aliases (`CATEGORY_ALIASES`), `AttributeCatalog`, `GeminiClient`, `REVIEW_LEVEL_SYSTEM_PROMPT` / `ATTRIBUTE_LEVEL_SYSTEM_PROMPT`, `analyze_review`, and `analyze_attributes`: **Implemented** (unit-tested).
- `FakeStructuredLLM` (`LLM_MODE=fake`): **Mock** (heuristic keyword/clause matching for dev/UI testing).
- Live Gemini calls (`@pytest.mark.live`): earlier live tests passed on `gemini-3.5-flash-lite` (2026-12-08 live run also completed 7 reviews on `gemini-3.5-flash-lite`); default `gemini-3.8-flash` hit instant HTTP `429` quota errors and remains **Not live-tested**.

---

## 1. Purpose and Responsibilities

Implement the taxonomy resolution, LLM client abstraction, and the two semantic analysis steps required by the assessment PDF ("two-level analysis"):
- Resolve canonical business categories across 5 assessment industries and brand-specific custom attribute hierarchies (`AttributeCatalog`).
- Wrap `google-genai` structured JSON schema output with bounded transient/parse retries and typed errors (`StructuredLLM` / `GeminiClient`), keeping all prompts out of node logic.
- Execute **Node 1 (`analyze_review`)** for holistic sentiment, sarcasm/irony detection, intent, and English summary fields.
- Execute **Node 2 (`analyze_attributes`)** using Node 1 context + catalog attributes, enforcing catalog names/parents and deduplicating duplicate attribute IDs by highest confidence.

---

## 2. Architecture and Folders

```text
core/
  attributes/
    defaults.py      DEFAULT_ATTRIBUTES (5 categories, 44 attrs), CATEGORY_ALIASES (25 aliases)
    catalog.py       AttributeCatalog, AttributeCatalogError
  llm/
    protocols.py     StructuredLLM protocol
    errors.py        LLMError -> LLMConfigError, LLMAuthError, LLMRateLimitError,
                     LLMServerError, LLMTimeoutError, LLMNetworkError, LLMResponseError
    gemini_client.py GeminiClient (structured JSON schema + retry/backoff)
    fake_client.py   FakeStructuredLLM (Mock)
  agents/review_intelligence/
    prompts/
      review_level.py     REVIEW_LEVEL_SYSTEM_PROMPT, build_review_level_prompt, escape_review_tags
      attribute_level.py  ATTRIBUTE_LEVEL_SYSTEM_PROMPT, build_attribute_level_prompt,
                          build_evidence_correction_note, NO_CONFIGURED_ATTRIBUTES_MESSAGE
    nodes/
      review_level.py     analyze_review()
      attribute_level.py  analyze_attributes(), _normalize_attributes()
```

---

## 3. Important Classes and Functions

| Name | Kind | Role |
|---|---|---|
| `DEFAULT_ATTRIBUTES` | Constant (`dict`) | Preconfigured defaults for `Restaurant / Hotel` (10), `Hospital / Healthcare` (9), `Retail / Shopping` (9), `Banking / Financial Services` (8), `Automobile / Service Center` (8). |
| `AttributeCatalog` | Domain class | Resolves categories case/space-insensitively (`resolve_category`), merges category defaults with brand-isolated custom attributes (`get_attributes`), validates parent existence and hierarchy acyclicity (`_validate_acyclic`). Unknown categories safely yield empty defaults so Node 2 proposes attributes dynamically. |
| `StructuredLLM` | `Protocol` | `async generate_structured(prompt, response_model, *, system_instruction=None, temperature=0.2) -> T`. Keeps nodes testable with fakes. |
| `GeminiClient` | Async LLM client | Sets `response_mime_type="application/json"` + `response_json_schema`, disables SDK retries so `GeminiClient` owns backoff (`gemini_max_retries`, `gemini_retry_base_delay`..`gemini_retry_max_delay`), retries parse errors (`gemini_parse_retries`), and classifies 401/403 (`LLMAuthError`), 429 (`LLMRateLimitError`), 5xx (`LLMServerError`), timeouts, and transport failures. |
| `escape_review_tags` | Pure helper | Escapes `<review>` / `</review>` inside untrusted customer text into `&lt;...&gt;` before prompt injection boundaries. |
| `analyze_review` | Node 1 (`async`) | Formats business context + rating (supporting only) + supported languages + `<review>` block; calls Gemini into `ReviewAnalysis`. |
| `analyze_attributes` | Node 2 (`async`) | Formats Node 1 output + configured `attribute_id \| name \| parent_id` rows (or `NO_CONFIGURED_ATTRIBUTES_MESSAGE`) + `<review>` + optional correction note; normalizes output via `_normalize_attributes`. |

---

## 4. Node Rules & Normalization Decisions

1. **Star Rating Is Context Only**: Both system prompts explicitly prioritize review text over star rating (`"Treat the star rating as supporting context only"`), requiring Node 1 to explain contradictions such as sarcastic 5-star reviews in `ai_analysis`.
2. **Original-Language Analysis, English Outputs**: Both prompts pass `Supported Languages: <REVIEW_INTELLIGENCE_SUPPORTED_LANGUAGES>`. Customer reviews in Tamil, Hindi, or mixed scripts are analyzed in their original language while all structured output fields (except verbatim `evidence`) are written in English.
3. **Catalog Is Source of Truth (`_normalize_attributes`)**:
   - Matched `attribute_id` -> overwrites `attribute`, `parent_attribute`, `attribute_category`, and forces `is_new=False` using catalog truth.
   - Unmatched `attribute_id` -> overwrites `attribute_category` and forces `is_new=True`.
   - Duplicate `attribute_id`s from the model -> logs a warning (`review_id`, `attribute_id`) and keeps the entry with higher `confidence`.
4. **Secret Safety**: `GeminiClient` validates non-blank `GEMINI_API_KEY` and `GEMINI_MODEL`, never logs the key, and logs only model, attempt count, latency, and `error_type`.

---

## 5. Concrete Example (`R102` & `R103` Concepts)

- **Sarcasm (`R102`, 5★)**: `"Waited 2 hours for a 5 minute check-up. Wonderful time management!"` -> Node 1 classifies `overall_sentiment=Negative` despite 5 stars; Node 2 maps waiting complaint to `waiting_time` (`Negative`) with non-null `recommended_improvement_area`.
- **Custom Attribute (`Spice Garden`)**: Brand custom attribute `valet_parking` (`parent_id="ambience"`) appears in Node 2's prompt *only* when `brand_id="Spice Garden"`, so `_normalize_attributes` sets `parent_attribute="Ambience"` and `is_new=False` while other brands never see `valet_parking`.

---

## 6. Verification & Tests

Offline tests collected and passing in `pytest -q`:
- `tests/unit/test_attributes.py` (8 tests): 5 category counts matching PDF, 25 aliases, unknown categories, brand isolation, parent chain, cross-category rejection, cycle detection.
- `tests/unit/test_gemini_client.py` (21 tests): missing key config error, JSON schema config pass-through, 401/403 non-retryable, 429/5xx/timeout/network exponential backoff, parse retries, key exclusion from errors/logs.
- `tests/unit/test_fake_llm.py` (14 tests): Agent 3 keyword/clause/star heuristics + missing `<review>` / unsupported model errors (plus Agent 4 mock methods).
- `tests/unit/test_review_level_node.py` (11 tests) & `tests/unit/test_attribute_level_node.py` (11 tests): `<review>` escaping, catalog normalization, `is_new`, duplicate `attribute_id` highest-confidence resolution, optional `business_description`.
- `tests/unit/test_supported_languages.py` (3 tests): `REVIEW_INTELLIGENCE_SUPPORTED_LANGUAGES` propagation.
- Live tests (`@pytest.mark.live`, not run automatically): `test_gemini_live.py` (1), `test_review_level_live.py` (3), `test_attribute_level_live.py` (1) passed in earlier `gemini-3.5-flash-lite` runs; `gemini-3.8-flash` remains `Not live-tested`.

**Next step:** [Step 3 — Evidence Validation & LangGraph](STEP_03_EVIDENCE_VALIDATION_GRAPH.md)

