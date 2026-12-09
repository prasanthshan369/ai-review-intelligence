# Review Sentiment & Attribute Intelligence Agent (Agent 3) — Requirements Coverage

Date: 2026-12-07 (updated 2026-12-08).

> [!NOTE]
> **Verification status**:
> - **Offline test suite (`pytest -q`)**: `798 passed, 44 deselected` (re-run 2026-12-09) across Agent 3 & Agent 4 (offline fake LLMs / in-memory fixtures).
> - **DB + API integration tests (`pytest -m db`)**: `20` tests collected overall (`10` Agent 3 tests in `test_db_repositories.py` + `test_api_agent3.py`, verified on local PostgreSQL in prior steps; not re-run in this docs pass).
> - **Live Gemini tests (`13` `@pytest.mark.live` tests)**: earlier Flash-Lite unit live tests passed on `gemini-3.5-flash-lite` (intermittent HTTP 503/429 observed); on 2026-12-08 a 7-review end-to-end live run succeeded on `gemini-3.5-flash-lite` ([COMPLIANCE_AUDIT.md](implementation/COMPLIANCE_AUDIT.md)), while default `gemini-3.8-flash` hit instant `429` quota limits and stays `Not live-tested`.
> - **Agent 4 (`Review Response Intelligence Agent`)**: **Implemented** (GBP import/publish **Mock**); see [response-requirements-coverage.md](response-requirements-coverage.md).

---

## 1. Section 3 A — Objectives & Requirements (`A.1`–`A.10`)

| PDF requirement | Status | Implementing file / function | Proving test(s) |
|---|---|---|---|
| **Objective**: Based on review context, business category and brand type | Partial (`brand type` covered only through brand custom attributes) | `core/schemas/review.py:ReviewInput`, `core/attributes/catalog.py:AttributeCatalog`, `core/agents/review_intelligence/prompts/review_level.py:build_review_level_prompt`, `prompts/attribute_level.py:build_attribute_level_prompt` | `tests/unit/test_attributes.py::test_brand_isolation`, `tests/unit/test_review_intelligence_graph.py::test_brand_a_custom_attribute_scoped_to_brand_a_only`, `tests/unit/test_review_level_node.py::test_prompt_includes_context_and_wraps_review_in_tags` |
| **A.1** Dynamically identify relevant attributes based on business category and industry. | Implemented | `core/attributes/catalog.py:AttributeCatalog.get_attributes`, `resolve_category`, `core/attributes/defaults.py:DEFAULT_ATTRIBUTES`, `prompts/attribute_level.py:build_attribute_level_prompt` | `tests/unit/test_attributes.py::test_all_five_categories_load_with_pdf_counts`, `tests/unit/test_review_intelligence_graph.py::test_unknown_category_passes_empty_catalog_and_succeeds` |
| **A.2** Extract all attributes mentioned explicitly or implicitly in the review. | Implemented | `core/agents/review_intelligence/prompts/attribute_level.py:ATTRIBUTE_LEVEL_SYSTEM_PROMPT` (rule 1), `nodes/attribute_level.py:analyze_attributes` | `tests/unit/test_attribute_level_node.py::test_known_attribute_gets_catalog_name_parent_and_is_new_false`, `tests/integration/test_attribute_level_live.py::test_live_restaurant_attribute_extraction` (passed in prior Flash-Lite run) |
| **A.3** Classify each attribute independently as Positive, Negative, Neutral or Mixed. | Implemented | `core/schemas/enums.py:Sentiment`, `core/schemas/analysis.py:AttributeSentiment.sentiment`, `ATTRIBUTE_LEVEL_SYSTEM_PROMPT` (rules 2, 8) | `tests/unit/test_schemas.py::test_mixed_attribute_allows_improvement_area`, `tests/unit/test_review_intelligence_graph.py::test_success_path_and_improvement_areas_deduped_in_order` |
| **A.4** Generate an attribute-level sentiment confidence score. | Implemented | `core/schemas/analysis.py:AttributeSentiment.confidence` (`Field(..., ge=0.0, le=1.0)`), `ATTRIBUTE_LEVEL_SYSTEM_PROMPT` (rule 2) | `tests/unit/test_schemas.py::test_invalid_confidence_rejected` |
| **A.5** Identify the specific customer feedback associated with each attribute. | Implemented | `core/schemas/analysis.py:AttributeSentiment.customer_feedback`, `evidence`, `ATTRIBUTE_LEVEL_SYSTEM_PROMPT` (rules 4–5), `core/validation/evidence.py:check_evidence` | `tests/unit/test_schemas.py::test_empty_attribute_sentiment_strings_rejected`, `tests/unit/test_evidence.py`, `tests/unit/test_evidence_check_node.py` |
| **A.6** Identify attributes that are not mentioned without assuming their sentiment. | Implemented | `ATTRIBUTE_LEVEL_SYSTEM_PROMPT` (rule 3: never output unmentioned attributes), `core/aggregation/not_mentioned.py:not_mentioned_by_review`, `api/schemas.py:JobResultsResponse.not_mentioned_attributes`, `web/src/features/results/EvidenceDrawer.tsx` | `tests/unit/test_attribute_level_node.py::test_empty_llm_attribute_list_returns_empty_list`, `tests/unit/test_not_mentioned_attributes.py`, `tests/unit/test_review_intelligence_jobs_service.py`, `web/src/features/results/EvidenceDrawer.test.tsx`, `tests/integration/test_attribute_level_live.py::test_live_restaurant_attribute_extraction` |
| **A.7** Support multiple attributes within a single review. | Implemented | `core/schemas/analysis.py:AttributeAnalysisResult.attributes`, `core/schemas/output.py:Agent3Output.attributes`, `core/excel/writer.py:write_agent3_excel` | `tests/unit/test_review_intelligence_graph.py::test_success_path_and_improvement_areas_deduped_in_order`, `tests/unit/test_excel_writer.py::test_write_agent3_excel_structure_failed_rows_importance_escaping_and_unicode` |
| **A.8** Identify recurring positive and negative attributes across multiple reviews. | Implemented | `core/aggregation/attributes.py:compute_attribute_importance`, `find_recurring`, `core/agents/review_intelligence/batch.py:run_agent3_batch` | `tests/unit/test_attribute_aggregation.py::test_find_recurring_thresholds`, `tests/unit/test_review_intelligence_batch.py::test_batch_preserves_order_and_respects_concurrency_limit` |
| **A.9** Allow brands to configure custom attributes. | Implemented | `core/attributes/catalog.py:AttributeCatalog.add_custom_attribute`, `api/routers/brands.py`, `api/services/brands.py`, `api/db/catalog_repository.py:add_brand_attribute`, `load_catalog` (re-exported via `api/db/repositories.py`) | `tests/unit/test_attributes.py::test_brand_isolation`, `tests/unit/test_api_validation.py::test_brand_validation_rejects_blank_brand_and_blank_attribute_fields`, `tests/unit/test_brands_service.py`, `tests/integration/test_db_repositories.py::test_custom_brand_attribute_persisted_and_scoped_by_brand`, `tests/integration/test_api_agent3.py::test_brand_attributes_create_list_duplicate_409_and_invalid_parent_422` |
| **A.10** Support attribute hierarchies and category-specific attribute definitions. | Implemented | `core/schemas/attributes.py:AttributeDefinition.parent_id`, `core/attributes/catalog.py:AttributeCatalog.get_children`, `get_parent_chain`, `validate_definitions`, `core/attributes/defaults.py:DEFAULT_ATTRIBUTES`, `nodes/attribute_level.py:_normalize_attributes` | `tests/unit/test_attributes.py::test_add_custom_attribute_hierarchy_and_parent_chain`, `test_invalid_and_cross_category_parent_rejected`, `test_cycle_rejected`, `tests/unit/test_attribute_level_node.py::test_known_attribute_gets_catalog_name_parent_and_is_new_false` |

---

## 2. Section 3 B — Business Categories & Attribute Taxonomy

| Category / feature | Status | Implementing file / symbol | Proving test(s) |
|---|---|---|---|
| **Restaurant / Hotel** (10 default attributes) | Implemented | `core/attributes/defaults.py:DEFAULT_ATTRIBUTES["Restaurant / Hotel"]` | `tests/unit/test_attributes.py::test_all_five_categories_load_with_pdf_counts` |
| **Hospital / Healthcare** (9 default attributes) | Implemented | `core/attributes/defaults.py:DEFAULT_ATTRIBUTES["Hospital / Healthcare"]` | `tests/unit/test_attributes.py::test_all_five_categories_load_with_pdf_counts` |
| **Retail / Shopping** (9 default attributes) | Implemented | `core/attributes/defaults.py:DEFAULT_ATTRIBUTES["Retail / Shopping"]` | `tests/unit/test_attributes.py::test_all_five_categories_load_with_pdf_counts` |
| **Banking / Financial Services** (8 default attributes) | Implemented | `core/attributes/defaults.py:DEFAULT_ATTRIBUTES["Banking / Financial Services"]` | `tests/unit/test_attributes.py::test_all_five_categories_load_with_pdf_counts` |
| **Automobile / Service Center** (8 default attributes) | Implemented | `core/attributes/defaults.py:DEFAULT_ATTRIBUTES["Automobile / Service Center"]` | `tests/unit/test_attributes.py::test_all_five_categories_load_with_pdf_counts` |
| **Category aliases** (25 aliases, case/space-insensitive) | Implemented | `core/attributes/defaults.py:CATEGORY_ALIASES`, `core/attributes/catalog.py:AttributeCatalog.resolve_category` | `tests/unit/test_attributes.py::test_resolve_category_canonical_and_aliases` |
| **Unknown category fallback** (empty defaults; LLM proposes attributes from description/review) | Implemented | `core/attributes/catalog.py:AttributeCatalog.get_attributes`, `prompts/attribute_level.py:NO_CONFIGURED_ATTRIBUTES_MESSAGE` | `tests/unit/test_attributes.py::test_unknown_category_returns_empty_or_brand_customs_without_error`, `tests/unit/test_review_intelligence_graph.py::test_unknown_category_passes_empty_catalog_and_succeeds` |
| **Brand custom attributes + cycle/parent validation** | Implemented | `core/attributes/catalog.py:AttributeCatalog.add_custom_attribute`, `validate_definitions`, `get_children`, `get_parent_chain`, `api/routers/brands.py` | `tests/unit/test_attributes.py::test_add_custom_attribute_hierarchy_and_parent_chain`, `test_cycle_rejected`, `test_brand_isolation` |

---

## 3. Section 3 C — Reference Review Example

- **Exact PDF example text**:
  `"The staff were very friendly and helpful. The service was quick, but the waiting area was not clean. Prices are also slightly expensive."`
- **Expected PDF output**: Overall `Mixed`; `Staff Behaviour` = `Positive`, `Service Quality` = `Positive`, `Cleanliness` = `Negative`, `Pricing` = `Negative`. (The PDF specifies no category, star rating, or business name for this example.)
- **How covered**:
  - **Live tests using the exact PDF text**:
    - `tests/integration/test_review_level_live.py::test_live_mixed_sentiment_review` (uses `"Hospital / Healthcare"`, `star_rating=3`; passed in prior `gemini-3.5-flash-lite` run, hit HTTP 503 on latest run).
    - `tests/integration/test_attribute_level_live.py::test_live_restaurant_attribute_extraction` (uses `"Restaurant / Hotel"`, `star_rating=3`, verifies `staff_behaviour=Positive`, `cleanliness=Negative`, `pricing=Negative`, and unmentioned food attributes excluded; passed in prior `gemini-3.5-flash-lite` run, hit HTTP 503 on latest run).
  - **Adapted sample `R101`**:
    - `scripts/make_sample_input.py` (`R101`, `CarePlus Clinic Adyar`, `Hospital / Healthcare`, `star_rating=3`) adapts the text to `"The staff were very polite and the service was quick, but the waiting room was dirty and prices are way too high."`
    - Covered by `tests/unit/test_schemas.py::test_valid_r101_end_to_end_schemas`, `tests/unit/test_run_agent3_excel.py::test_make_sample_input_creates_10_valid_rows`, and `tests/integration/test_review_intelligence_live.py::test_agent3_live_r101_restaurant_end_to_end` (`@pytest.mark.live`, not run).

---

## 4. Section 3 D — Excel Sheet 1, Sheet 2 Columns & Additional Fields

### Sheet 1: `Review Summary` (`core/schemas/excel_rows.py:ReviewSummaryRow`, `core/excel/writer.py:_build_summary_row`)

| PDF Sheet 1 column | Status | Implementing field / mapping | Proving test(s) |
|---|---|---|---|
| `Review ID` | Implemented | `ReviewSummaryRow.review_id` (`Agent3Output.review_id`) | `tests/unit/test_schemas.py::test_excel_row_aliases_match_pdf_columns_in_order`, `tests/unit/test_excel_writer.py::test_write_agent3_excel_structure_failed_rows_importance_escaping_and_unicode` |
| `Business Name` | Implemented | `ReviewSummaryRow.business_name` (`ReviewInput.business_name`) | Same as above |
| `Business Category` | Implemented | `ReviewSummaryRow.business_category` (`ReviewInput.business_category`) | Same as above |
| `Overall Sentiment` | Implemented | `ReviewSummaryRow.overall_sentiment` (`ReviewAnalysis.overall_sentiment.value`, blank on failed row) | Same as above |
| `Overall Sentiment Score` | Implemented | `ReviewSummaryRow.overall_sentiment_score` (`ReviewAnalysis.overall_confidence`, blank on failed row) | Same as above |
| `Customer Experience` | Implemented | `ReviewSummaryRow.customer_experience` (`ReviewAnalysis.customer_experience`) | Same as above |
| `Key Topics` | Implemented | `ReviewSummaryRow.key_topics` (`"; ".join(analysis.key_topics)`) | Same as above |
| `Positive Aspects` | Implemented | `ReviewSummaryRow.positive_aspects` (`"; ".join(analysis.positive_aspects)`) | Same as above |
| `Negative Aspects` | Implemented | `ReviewSummaryRow.negative_aspects` (`"; ".join(analysis.negative_aspects)`) | Same as above |
| `Customer Intent` | Implemented | `ReviewSummaryRow.customer_intent` (`ReviewAnalysis.customer_intent`) | Same as above |
| `Complaint Category` | Partial (single primary category in Sheet 1 cell) | `ReviewSummaryRow.complaint_category` takes `analysis.complaint_categories[0]` (full list preserved in JSON `ReviewAnalysis.complaint_categories` and PostgreSQL JSONB) | `tests/unit/test_excel_writer.py::test_write_agent3_excel_structure_failed_rows_importance_escaping_and_unicode` |
| `AI Analysis` | Implemented | `ReviewSummaryRow.ai_analysis` (`analysis.ai_analysis`, or `"Analysis failed: <error>"` on failed rows) | Same as above |
| `Processing Date` | Implemented | `ReviewSummaryRow.processing_date` (`_format_processing_date` in UTC `"%Y-%m-%d %H:%M:%S UTC"`) | Same as above |

> [!NOTE]
> **v2 Export Extras (Beyond PDF)**: `core/excel/writer.py` appends `SHEET1_EXTRA_COLUMNS` (`Brand Name`, `Review Text`, `Star Rating`, `GBP Location ID`, `Reviewer Name`, `Review Date`, `Business Description`) after the 13 PDF columns on Sheet 1 and sets custom document properties (`ari_format = "review_intelligence_export"`, `ari_format_version = "2"`) so Agent 3 exports can feed Agent 4 directly without re-running Agent 3. All 13 PDF Sheet 1 columns and all 11 Sheet 2 columns remain identical in name and order.

### Sheet 2: `Attribute-Level Sentiment` (`core/schemas/excel_rows.py:AttributeSentimentRow`, `core/excel/writer.py:write_agent3_excel`)

| PDF Sheet 2 column | Status | Implementing field / mapping | Proving test(s) |
|---|---|---|---|
| `Review ID` | Implemented | `AttributeSentimentRow.review_id` (`Agent3Output.review_id`) | `tests/unit/test_schemas.py::test_excel_row_aliases_match_pdf_columns_in_order`, `tests/unit/test_excel_writer.py::test_write_agent3_excel_structure_failed_rows_importance_escaping_and_unicode` |
| `Attribute` | Implemented | `AttributeSentimentRow.attribute` (`AttributeSentiment.attribute`) | Same as above |
| `Sentiment` | Implemented | `AttributeSentimentRow.sentiment` (`AttributeSentiment.sentiment.value`) | Same as above |
| `Customer Feedback` | Implemented | `AttributeSentimentRow.customer_feedback` (`AttributeSentiment.customer_feedback`) | Same as above |
| `Attribute ID` | Implemented | `AttributeSentimentRow.attribute_id` (`AttributeSentiment.attribute_id`) | Same as above |
| `Parent Attribute` | Implemented | `AttributeSentimentRow.parent_attribute` (`AttributeSentiment.parent_attribute`) | Same as above |
| `Attribute Category` | Implemented | `AttributeSentimentRow.attribute_category` (`AttributeSentiment.attribute_category`) | Same as above |
| `Sentiment Confidence` | Implemented | `AttributeSentimentRow.sentiment_confidence` (`AttributeSentiment.confidence`) | Same as above |
| `Evidence / Review Text` | Implemented | `AttributeSentimentRow.evidence_review_text` (`AttributeSentiment.evidence`) | Same as above |
| `Attribute Importance` | Partial (frequency formula) | `AttributeSentimentRow.attribute_importance` looked up by `(business_name, attribute_id)` from `BatchAnalysisResponse.attribute_importance` (`mention_count / successful_reviews_of_business`) | `tests/unit/test_excel_writer.py::test_write_agent3_excel_structure_failed_rows_importance_escaping_and_unicode`, `tests/unit/test_attribute_aggregation.py` |
| `Recommended Improvement Area` | Implemented | `AttributeSentimentRow.recommended_improvement_area` (`AttributeSentiment.recommended_improvement_area`) | Same as above |

### Additional Fields (JSON, Excel Input, and API)

| Additional field / model | Status | Implementing file / symbol | Proving test(s) |
|---|---|---|---|
| Optional input columns (`GBP Location ID`, `Reviewer Name`, `Review Date`, `Business Description`) | Implemented | `core/schemas/review.py:ReviewInput`, `core/excel/reader.py:_HEADER_TO_FIELD` | `tests/unit/test_excel_reader.py::test_read_valid_excel_with_optional_fields_and_dates` |
| Per-review `status`, `error`, `evidence_issues`, `recommended_improvement_areas` | Implemented | `core/schemas/output.py:Agent3Output`, `core/agents/review_intelligence/runner.py:run_agent3` | `tests/unit/test_schemas.py::test_success_without_analysis_and_failed_without_error_rejected`, `tests/unit/test_review_intelligence_graph.py::test_invalid_evidence_dropped_fills_evidence_issues_and_still_succeeds` |
| Attribute `is_new` flag | Implemented | `core/schemas/analysis.py:AttributeSentiment.is_new`, `nodes/attribute_level.py:_normalize_attributes` | `tests/unit/test_attribute_level_node.py::test_unknown_attribute_gets_is_new_true_and_category_overwritten` |
| Batch summary fields (`attribute_importance`, `recurring_positive`, `recurring_negative`, `total`, `succeeded`, `failed`) & per-sentiment counts | Implemented | `core/schemas/output.py:AttributeImportance`, `BatchAnalysisResponse`, `core/agents/review_intelligence/batch.py:run_agent3_batch` | `tests/unit/test_schemas.py::test_wrong_batch_counts_rejected`, `test_duplicate_review_id_in_batch_results_rejected`, `tests/unit/test_review_intelligence_batch.py`, `tests/unit/test_attribute_aggregation.py` |

---

## 5. Section 3 E — Two-Level Analysis, PDF Input List, `TASK 1–10`, and PDF Output List

### Two-Level Execution & PDF `INPUT` List

| PDF input field | Status | Implementing file / symbol | Proving test(s) |
|---|---|---|---|
| `Brand Name` | Implemented | `core/schemas/review.py:ReviewInput.brand_name`, `build_review_level_prompt`, `runner.py:run_agent3` (brand catalog lookup) | `tests/unit/test_review_level_node.py::test_prompt_includes_context_and_wraps_review_in_tags`, `tests/unit/test_review_intelligence_graph.py::test_brand_a_custom_attribute_scoped_to_brand_a_only` |
| `Business Name` | Implemented | `core/schemas/review.py:ReviewInput.business_name`, `build_review_level_prompt` | `tests/unit/test_review_level_node.py::test_prompt_includes_context_and_wraps_review_in_tags`, `tests/unit/test_attribute_aggregation.py::test_two_businesses_kept_separate` |
| `Business Category` | Implemented | `core/schemas/review.py:ReviewInput.business_category`, `AttributeCatalog.resolve_category`, `build_review_level_prompt`, `build_attribute_level_prompt` | `tests/unit/test_review_level_node.py::test_prompt_includes_context_and_wraps_review_in_tags`, `tests/unit/test_attribute_level_node.py::test_prompt_contains_attributes_node1_context_and_escaped_review` |
| `Business Description` | Implemented | `core/schemas/review.py:ReviewInput.business_description`, `build_review_level_prompt`, `build_attribute_level_prompt` | `tests/unit/test_review_level_node.py::test_prompt_omits_business_description_line_when_none`, `tests/unit/test_review_intelligence_graph.py::test_unknown_category_passes_empty_catalog_and_succeeds` |
| `Customer Review` | Implemented | `core/schemas/review.py:ReviewInput.review_text`, `<review>...</review>` via `escape_review_tags` in `build_review_level_prompt` & `build_attribute_level_prompt` | `tests/unit/test_review_level_node.py::test_prompt_injection_stays_inside_review_tags`, `test_review_closing_tag_inside_text_is_escaped` |
| `Star Rating` | Implemented | `core/schemas/review.py:ReviewInput.star_rating` (`1..5`), passed as supporting context only in both prompts | `tests/unit/test_schemas.py::test_invalid_star_rating_rejected`, `tests/unit/test_review_level_node.py::test_system_prompt_specifies_supporting_star_rating_and_english_output` |
| `Configured Business Attributes` | Implemented | `AttributeCatalog.get_attributes` -> `build_attribute_level_prompt` (`attribute_id \| name \| parent_id` or `NO_CONFIGURED_ATTRIBUTES_MESSAGE`) | `tests/unit/test_attribute_level_node.py::test_prompt_contains_attributes_node1_context_and_escaped_review`, `test_prompt_uses_none_configured_message_when_attributes_empty` |
| `Supported Language` | Implemented (fixed 2026-12-08) | `core/config.py:Settings.review_intelligence_supported_languages` (`REVIEW_INTELLIGENCE_SUPPORTED_LANGUAGES`, default `"English, Tamil, Hindi"`) passed to `build_review_level_prompt` & `build_attribute_level_prompt`; analyzes in original script, outputs structured fields in English and verbatim `evidence` in original language | `tests/unit/test_supported_languages.py`, `tests/unit/test_review_level_node.py::test_tamil_review_text_is_passed_unchanged`, `tests/unit/test_evidence.py::test_tamil_exact_match_is_valid`, `tests/integration/test_review_level_live.py::test_live_tamil_review_returns_english_output` (passed on Flash-Lite) |

### PDF Prompt `TASK 1–10` (Across Node 1 & Node 2)

| Task # | Implemented prompt & pipeline rule | Implementing file / symbol | Proving test(s) |
|---|---|---|---|
| **TASK 1** | Understand full review context before judging overall sentiment (`REVIEW_LEVEL_SYSTEM_PROMPT` rule 1; Node 1 `analyze_review`) | `core/agents/review_intelligence/prompts/review_level.py`, `nodes/review_level.py:analyze_review` | `tests/unit/test_review_level_node.py::test_analyze_review_returns_fake_analysis_and_records_call` |
| **TASK 2** | Detect sarcasm, irony, implicit feedback, and contextual meaning (`REVIEW_LEVEL_SYSTEM_PROMPT` rule 2; `ATTRIBUTE_LEVEL_SYSTEM_PROMPT` rule 8) | `prompts/review_level.py`, `prompts/attribute_level.py` | `tests/integration/test_review_level_live.py::test_live_sarcastic_five_star_negative_review` (passed on Flash-Lite) |
| **TASK 3** | Treat star rating as supporting context only; explain contradictions with review text in `ai_analysis` (`REVIEW_LEVEL_SYSTEM_PROMPT` rules 3–4; `ATTRIBUTE_LEVEL_SYSTEM_PROMPT` rule 9) | `prompts/review_level.py`, `prompts/attribute_level.py` | `tests/unit/test_review_level_node.py::test_system_prompt_specifies_supporting_star_rating_and_english_output` |
| **TASK 4** | Extract customer intent (`'Not stated'` when unclear), empty `complaint_categories` when none, and grounded positive/negative aspects (`REVIEW_LEVEL_SYSTEM_PROMPT` rules 5–7) | `prompts/review_level.py`, `core/schemas/analysis.py:ReviewAnalysis` | `tests/unit/test_review_level_node.py::test_system_prompt_specifies_supporting_star_rating_and_english_output`, `tests/unit/test_schemas.py::test_empty_review_analysis_strings_rejected` |
| **TASK 5** | Identify every attribute mentioned explicitly or implicitly and never guess unmentioned attributes (`ATTRIBUTE_LEVEL_SYSTEM_PROMPT` rules 1, 3) | `prompts/attribute_level.py`, `nodes/attribute_level.py:analyze_attributes` | `tests/unit/test_attribute_level_node.py::test_empty_llm_attribute_list_returns_empty_list`, `tests/integration/test_attribute_level_live.py::test_live_restaurant_attribute_extraction` |
| **TASK 6** | Classify each mentioned attribute independently (`Positive`/`Negative`/`Neutral`/`Mixed`) with confidence `0.0..1.0` and short English `customer_feedback` (`ATTRIBUTE_LEVEL_SYSTEM_PROMPT` rules 2, 4; `REVIEW_LEVEL_SYSTEM_PROMPT` rule 9) | `prompts/attribute_level.py`, `core/schemas/analysis.py:AttributeSentiment` | `tests/unit/test_schemas.py::test_invalid_confidence_rejected`, `tests/unit/test_attribute_level_node.py::test_duplicate_attribute_ids_keep_highest_confidence_and_log_warning` |
| **TASK 7** | Ground every attribute with exact verbatim `evidence` in the review's original language (`ATTRIBUTE_LEVEL_SYSTEM_PROMPT` rule 5; correction note `build_evidence_correction_note`) | `prompts/attribute_level.py`, `core/validation/evidence.py:check_evidence`, `nodes/evidence_check.py:validate_and_correct` | `tests/unit/test_evidence.py`, `tests/unit/test_evidence_check_node.py::test_correction_succeeds_keeps_earlier_valid_and_replaces_fixed`, `test_omitted_attribute_on_correction_moved_to_dropped_and_not_retried` |
| **TASK 8** | Set `recommended_improvement_area` only when attribute sentiment is `Negative` or `Mixed` (`null` otherwise) (`ATTRIBUTE_LEVEL_SYSTEM_PROMPT` rule 6) | `prompts/attribute_level.py`, `core/schemas/analysis.py:AttributeSentiment._validate_improvement_area`, `runner.py:_collect_improvement_areas` | `tests/unit/test_schemas.py::test_mixed_attribute_allows_improvement_area`, `test_improvement_area_forbidden_on_positive_or_neutral_attribute` |
| **TASK 9** | Prefer configured `attribute_id` (`is_new=false`), or propose `snake_case` `attribute_id` (`is_new=true`) + `parent_attribute` only for distinct unconfigured attributes (`ATTRIBUTE_LEVEL_SYSTEM_PROMPT` rule 7) | `prompts/attribute_level.py`, `nodes/attribute_level.py:_normalize_attributes` | `tests/unit/test_attribute_level_node.py::test_known_attribute_gets_catalog_name_parent_and_is_new_false`, `test_unknown_attribute_gets_is_new_true_and_category_overwritten` |
| **TASK 10** | Support English/Tamil/Hindi/mixed inputs with English analysis output and untrusted `<review>` tag prompt-injection defense (`REVIEW_LEVEL_SYSTEM_PROMPT` rules 8, 10; `ATTRIBUTE_LEVEL_SYSTEM_PROMPT` rule 10) | `prompts/review_level.py:escape_review_tags`, `prompts/attribute_level.py` | `tests/unit/test_review_level_node.py::test_prompt_injection_stays_inside_review_tags`, `test_review_closing_tag_inside_text_is_escaped`, `test_tamil_review_text_is_passed_unchanged` |

### PDF `OUTPUT` List (Structured JSON Fields)

| PDF output field | Status | Implementing schema field | Proving test(s) |
|---|---|---|---|
| `Overall sentiment` | Implemented | `core/schemas/analysis.py:ReviewAnalysis.overall_sentiment` | `tests/unit/test_schemas.py::test_valid_r101_end_to_end_schemas`, `tests/unit/test_gemini_client.py::test_success_returns_review_analysis_and_passes_json_schema_config` |
| `Overall confidence` | Implemented | `core/schemas/analysis.py:ReviewAnalysis.overall_confidence` | `tests/unit/test_schemas.py::test_invalid_confidence_rejected` |
| `Customer experience summary` | Implemented | `core/schemas/analysis.py:ReviewAnalysis.customer_experience` (+ `ai_analysis`) | `tests/unit/test_schemas.py::test_empty_review_analysis_strings_rejected` |
| `Identified attributes` | Implemented | `core/schemas/analysis.py:AttributeAnalysisResult.attributes` (`attribute_id`, `attribute`, `parent_attribute`, `attribute_category`, `is_new`), `Agent3Output.attributes` | `tests/unit/test_attribute_level_node.py::test_known_attribute_gets_catalog_name_parent_and_is_new_false`, `tests/unit/test_review_intelligence_graph.py::test_success_path_and_improvement_areas_deduped_in_order` |
| `Attribute-level sentiment` | Implemented | `core/schemas/analysis.py:AttributeSentiment.sentiment` | `tests/unit/test_schemas.py::test_valid_r101_end_to_end_schemas` |
| `Attribute confidence` | Implemented | `core/schemas/analysis.py:AttributeSentiment.confidence` | `tests/unit/test_schemas.py::test_invalid_confidence_rejected` |
| `Supporting review text` | Implemented | `core/schemas/analysis.py:AttributeSentiment.evidence` (verified by `core/validation/evidence.py`) | `tests/unit/test_evidence.py`, `tests/unit/test_evidence_check_node.py` |
| `Positive aspects` | Implemented | `core/schemas/analysis.py:ReviewAnalysis.positive_aspects` | `tests/unit/test_schemas.py::test_valid_r101_end_to_end_schemas` |
| `Negative aspects` | Implemented | `core/schemas/analysis.py:ReviewAnalysis.negative_aspects` | `tests/unit/test_schemas.py::test_valid_r101_end_to_end_schemas` |
| `Customer intent` | Implemented | `core/schemas/analysis.py:ReviewAnalysis.customer_intent` | `tests/unit/test_schemas.py::test_empty_review_analysis_strings_rejected` |
| `Complaint categories` | Implemented | `core/schemas/analysis.py:ReviewAnalysis.complaint_categories` | `tests/unit/test_schemas.py::test_valid_r101_end_to_end_schemas` |
| `Recommended improvement areas` | Implemented | `core/schemas/analysis.py:AttributeSentiment.recommended_improvement_area`, `core/schemas/output.py:Agent3Output.recommended_improvement_areas` | `tests/unit/test_schemas.py::test_mixed_attribute_allows_improvement_area`, `tests/unit/test_review_intelligence_graph.py::test_success_path_and_improvement_areas_deduped_in_order` |

---

## 6. Beyond Section 3 (Infrastructure, Validation, CLI & API)

| Feature beyond PDF Section 3 | Status | Implementing file / function | Proving test(s) |
|---|---|---|---|
| **Excel ingestion + CLI runner** | Implemented | `core/excel/reader.py:read_reviews_excel`, `scripts/make_sample_input.py:build_sample_workbook`, `scripts/run_review_intelligence_excel.py:run_excel` | `tests/unit/test_excel_reader.py`, `tests/unit/test_run_agent3_excel.py` |
| **FastAPI endpoints & background jobs** | Implemented (DB + API tests passed on local PostgreSQL; live `uvicorn` + Gemini not run) | `api/main.py`, `api/routers/review_intelligence.py`, `api/routers/brands.py`, `api/services/{review_intelligence_jobs,review_intelligence_uploads,brands}.py`, `api/schemas.py` | `tests/unit/test_api_validation.py`, `tests/unit/test_review_intelligence_{routes,jobs_service,uploads}.py`, `tests/unit/test_brands_{api,service}.py`, `tests/integration/test_api_agent3.py` (`@pytest.mark.db`, 5 passed on local PostgreSQL) |
| **PostgreSQL persistence & Alembic migrations** | Implemented (DB tests passed on local PostgreSQL) | `api/db/models.py`, `api/db/mappers.py`, `api/db/{job,review,catalog,agent3}_repository.py` (`repositories.py`), `api/db/session.py`, `migrations/versions/0001_initial_schema.py` | `tests/unit/test_db_mappers.py`, `tests/integration/test_db_repositories.py` (`@pytest.mark.db`, 5 passed on local PostgreSQL) |
| **Deterministic verbatim evidence validator & drop-not-fail retries** | Implemented | `core/validation/evidence.py:check_evidence`, `check_all`, `nodes/evidence_check.py:validate_and_correct` | `tests/unit/test_evidence.py`, `tests/unit/test_evidence_check_node.py` |
| **Excel formula injection escaping** | Implemented | `core/excel/writer.py:_write_sheet` (`cell.data_type = "s"`) | `tests/unit/test_excel_writer.py::test_write_agent3_excel_structure_failed_rows_importance_escaping_and_unicode` |
| **Gemini retry/backoff & PII/key-safe error sanitization** | Implemented | `core/llm/gemini_client.py:GeminiClient`, `_map_api_error`, `core/agents/review_intelligence/graph.py:_format_llm_error`, `core/agents/review_intelligence/batch.py`, `core/logging_config.py` | `tests/unit/test_gemini_client.py`, `tests/unit/test_review_intelligence_graph.py::test_logs_and_error_exclude_review_text_and_pii`, `tests/unit/test_review_intelligence_batch.py`, `tests/unit/test_logging_config.py` |
