# Requirement Coverage Matrix

**Project:** AI Review Intelligence (ProManage technical assessment)
**Scope:** Agent 3, *AI Review Sentiment & Attribute-Level Intelligence Agent* (PDF section 3), and Agent 4, *AI Intelligent Review Auto-Response Generation Agent* (PDF section 4).
**Source of requirements:** `docs/reference/assessment.pdf` ("Automation Agent Requirements – GBP", 11 pages).
**Date:** 2026-12-08

This document maps every Agent 3 and Agent 4 requirement in the assessment PDF to the feature that implements it. For each one it gives the status, the API endpoint, the source files and the test evidence. Anything that is simulated, mocked or not built is listed as such.

---

## 1. How to read this document

| Status | Meaning |
|---|---|
| **Completed** | Built and covered by automated tests. The tests run against the real code. Gemini and embeddings are replaced with test doubles unless the row says it was live-tested. |
| **Partial** | Built, but part of the PDF wording is not fully met, or it has only been checked on a small live sample. The row explains what is missing. |
| **Simulated** | Works end to end against a stand-in (for example the Mock GBP publisher). No real external system is called. |
| **Not implemented** | Not built. Listed in section 7. |

Test evidence is given as `file::test_name`. Unit tests live in `tests/unit/`, PostgreSQL/API integration tests in `tests/integration/` (marker `db`), live Gemini tests in `tests/integration/` (marker `live`), and frontend tests next to the components in `web/src/`.

Agents 1 (GBP profile scraping) and 2 (call recording analysis) are also in the PDF. They are **out of scope** for this submission and were not built.

---

## 2. Honest implementation status

These points apply to the whole system. Wherever this document says "Gemini", it means the configured model, live-tested only as described below.

| Area | What is real | What is simulated or limited |
|---|---|---|
| **Review analysis (Agent 3)** | Real Gemini calls with structured JSON output (`core/llm/gemini_client.py`) when `LLM_MODE=gemini`. | `LLM_MODE=fake` uses `FakeStructuredLLM` (deterministic, no API call). It is for tests and offline development only. |
| **Reply generation (Agent 4)** | Real Gemini generation, a real Gemini LLM guardrail judge and real `gemini-embedding-2` embeddings stored in Qdrant. | `RESPONSE_EMBEDDING_PROVIDER=fake` uses a hashed bag-of-words `FakeEmbedder`. It is for tests only and is not semantic. |
| **"Try with sample data" button** | Runs the full pipeline (upload, job, database, approval, Mock publish). | **Simulated AI.** A sample-data job never calls Gemini, even when `LLM_MODE=gemini`. Agent 3 uses the fake LLM, and replies (and edits to them) use the fake LLM and fake embeddings (`api/services/demo.py`, `api/services/response_jobs.py`, `api/services/response_actions.py`). |
| **Publishing replies to Google** | Full approval and publish workflow, publish status, publish date, publishing history. | **Simulated.** `MockGBPPublisher` (`core/publishing/mock_publisher.py`) makes no network call and posts nothing to Google. It returns a fake reply id (`mock-gbp-reply-…`). |
| **Importing reviews from GBP** | `ReviewSource` interface and a mapper for the GBP `reviews.list` shape. | **Simulated.** `MockGBPReviewSource` reads a local fixture (`data/samples/mock_gbp_reviews.json`). No Google API call. |
| **Access control** | A shared demo passcode is exchanged for a signed HS256 JWT (PyJWT). All API routes except `/health` and `/auth/*` require the token. | **Not full user authentication.** There is one shared passcode, no user accounts, no roles, and the approver's identity is not recorded. |
| **Models used in testing** | Live runs used `gemini-3.5-flash-lite` (generation, analysis, judge) and `gemini-embedding-2` (embeddings). | The configured default `GEMINI_MODEL=gemini-3.8-flash` is **not live-tested**. Every call returned HTTP 429 (no quota on the test key). The model is set in `.env`. |

### Live Gemini evidence (recorded 2026-12-08, `gemini-3.5-flash-lite`)

- A 7-review end-to-end run (Agent 3, then Agent 4) produced `total=7, succeeded=7, failed=0, flagged=1, approval_required=2`. It included the 5 PDF section A reviews, a bank complaint with a legal threat (flagged) and a Tamil review (answered in Tamil). Output: `data/output/response_live_lite.xlsx`. Details: `docs/implementation/COMPLIANCE_AUDIT.md`.
- An earlier 2-review Agent 4 live run found that the LLM judge flagged the reviewer's first name as an "invented fact". This was fixed (`test_prompt_gives_reviewer_first_name_so_it_is_not_flagged_as_invented`).
- Individual live tests (`pytest -m live`, 13 tests) passed on `gemini-3.5-flash-lite` at least once, with intermittent upstream 429 and 503 errors. These include sarcasm, Tamil, the PDF mixed example, the guardrail judge, reply generation and embeddings.

### Automated checks (re-run on 2026-12-08)

| Check | Result |
|---|---|
| `pytest -q` (offline: fake LLM, fake embeddings, Qdrant `:memory:`) | 798 passed, 44 deselected |
| `pytest -m db` (local PostgreSQL) | 31 passed |
| `ruff check .`, `mypy core`, `mypy api` | clean |
| `web/`: `npm test` / `lint` / `typecheck` / `build` | 168 tests in 32 files passed; lint, typecheck and build clean |

> Re-run on 2026-12-08 on the current `development` working tree, including the passcode/JWT and sample-data changes. Live Gemini tests (`pytest -m live`) were not re-run.

---

## 3. Agent 3: Review Sentiment & Attribute-Level Intelligence

**Pipeline:** LangGraph graph `review_level` → `attribute_level` → `evidence_check` (`core/agents/review_intelligence/graph.py`), batch runner (`batch.py`), PostgreSQL persistence and an Excel export.

**Endpoints (all under `/review-intelligence`):**
`POST /jobs/excel` (upload .xlsx, 202) · `POST /jobs` (JSON reviews, 202) · `GET /jobs/{job_id}` (status) · `GET /jobs/{job_id}/results` (JSON results, 409 until done) · `GET /jobs/{job_id}/excel` (two-sheet workbook) · `POST /brands/{brand_name}/attributes` and `GET /brands/{brand_name}/attributes` (custom attributes). The old `/agent3/...` prefix is kept as a hidden, deprecated alias.

### 3.A Functional requirements

| # | PDF requirement | Status | How it is met | API | Source files | Test evidence |
|---|---|---|---|---|---|---|
| Obj. | Classify each attribute "based on the review context, business category and brand type" | **Partial** | Review context and business category are used. "Brand type" is covered only through brand-specific custom attributes. There is no separate brand-type field. | `POST /review-intelligence/jobs[/excel]` | `core/attributes/catalog.py`, `core/schemas/review.py`, `core/agents/review_intelligence/prompts/*.py` | `tests/unit/test_attributes.py::test_brand_isolation`, `tests/unit/test_review_intelligence_graph.py::test_brand_a_custom_attribute_scoped_to_brand_a_only` |
| A.1 | Dynamically identify relevant attributes by business category and industry | **Completed** | Category defaults for 5 industries, 25 category aliases, and model-proposed attributes for unknown categories | jobs endpoints | `core/attributes/defaults.py`, `core/attributes/catalog.py` (`resolve_category`, `get_attributes`), `prompts/attribute_level.py` | `test_attributes.py::test_all_five_categories_load_with_pdf_counts`, `::test_resolve_category_canonical_and_aliases`, `test_review_intelligence_graph.py::test_unknown_category_passes_empty_catalog_and_succeeds` |
| A.2 | Extract attributes mentioned explicitly or implicitly | **Completed** | Attribute prompt rule 1, Node 2 `analyze_attributes`. Live-checked on the PDF example. | jobs endpoints | `core/agents/review_intelligence/nodes/attribute_level.py`, `prompts/attribute_level.py` | `test_attribute_level_node.py::test_known_attribute_gets_catalog_name_parent_and_is_new_false`; live `tests/integration/test_attribute_level_live.py::test_live_restaurant_attribute_extraction` |
| A.3 | Classify each attribute independently as Positive / Negative / Neutral / Mixed | **Completed** | `Sentiment` enum enforced by the Pydantic schema and Gemini's JSON schema | jobs endpoints | `core/schemas/enums.py`, `core/schemas/analysis.py` | `test_schemas.py::test_mixed_attribute_allows_improvement_area`, `test_review_intelligence_graph.py::test_success_path_and_improvement_areas_deduped_in_order` |
| A.4 | Attribute-level sentiment confidence score | **Completed** | `AttributeSentiment.confidence` (0.0–1.0, validated). Exported as "Sentiment Confidence". | `/results`, `/excel` | `core/schemas/analysis.py` | `test_schemas.py::test_invalid_confidence_rejected` |
| A.5 | Specific customer feedback for each attribute | **Completed** | `customer_feedback` plus verbatim `evidence`. Evidence is checked against the review text, with one correction retry; unsupported evidence is dropped. | `/results`, `/excel` | `core/validation/evidence.py`, `nodes/evidence_check.py` | `tests/unit/test_evidence.py`, `test_evidence_check_node.py::test_correction_succeeds_keeps_earlier_valid_and_replaces_fixed` |
| A.6 | Identify attributes not mentioned, without assuming sentiment | **Completed** | The prompt forbids sentiment for unmentioned attributes. Each review lists `not_mentioned_attributes` in the API and the UI evidence drawer. This is not in the Excel export, because the PDF fixes those columns. | `GET /review-intelligence/jobs/{id}/results` | `core/aggregation/not_mentioned.py`, `api/services/review_intelligence_jobs.py`, `web/src/features/results/EvidenceDrawer.tsx` | `tests/unit/test_not_mentioned_attributes.py`, `test_attribute_level_node.py::test_empty_llm_attribute_list_returns_empty_list`, `web/src/features/results/EvidenceDrawer.test.tsx` |
| A.7 | Multiple attributes in a single review | **Completed** | A list of attributes per review, with one Sheet 2 row per attribute | `/results`, `/excel` | `core/schemas/analysis.py`, `core/excel/writer.py` | `test_excel_writer.py::test_write_agent3_excel_structure_failed_rows_importance_escaping_and_unicode` |
| A.8 | Recurring positive and negative attributes across reviews | **Completed** | Per-business aggregation (an attribute recurs at 2 or more mentions). Shown in the API and the dashboard, not in Excel, because the PDF does not list it as an Excel column. | `GET /review-intelligence/jobs/{id}/results` | `core/aggregation/attributes.py` (`compute_attribute_importance`, `find_recurring`), `web/src/features/results/RecurringLists.tsx` | `test_attribute_aggregation.py::test_find_recurring_thresholds`, `::test_two_businesses_kept_separate` |
| A.9 | Brands can configure custom attributes | **Completed** | Brand-scoped custom attributes stored in PostgreSQL. Used by later jobs for that brand only. Managed in the "Brand settings" page. | `POST` / `GET /brands/{brand_name}/attributes` (201 / 409 / 422) | `api/routers/brands.py`, `api/services/brands.py`, `api/db/catalog_repository.py`, `web/src/features/brands/` | `tests/integration/test_api_agent3.py::test_brand_attributes_create_list_duplicate_409_and_invalid_parent_422`, `tests/integration/test_db_repositories.py::test_custom_brand_attribute_persisted_and_scoped_by_brand` |
| A.10 | Attribute hierarchies and category-specific definitions | **Completed** | `parent_id` hierarchy, parent chain lookup, cycle and cross-category checks. Exported as "Parent Attribute" and "Attribute Category". | `/brands/...`, `/excel` | `core/schemas/attributes.py`, `core/attributes/catalog.py` | `test_attributes.py::test_add_custom_attribute_hierarchy_and_parent_chain`, `::test_cycle_rejected`, `::test_invalid_and_cross_category_parent_rejected` |

### 3.B Dynamic business categories

| PDF item | Status | Implementation | Test evidence |
|---|---|---|---|
| Not one fixed attribute set; attributes depend on category, industry, services and brand configuration | **Completed** | Category defaults, brand custom attributes, `is_new` attributes proposed by the model, and the business description passed to both prompts | `test_attribute_level_node.py::test_unknown_attribute_gets_is_new_true_and_category_overwritten`, `test_review_level_node.py::test_prompt_omits_business_description_line_when_none` |
| Restaurant/Hotel (10), Hospital/Healthcare (9), Retail/Shopping (9), Banking/Financial (8), Automobile/Service Center (8) example attributes | **Completed** | `core/attributes/defaults.py:DEFAULT_ATTRIBUTES` (same counts as the PDF tables) | `test_attributes.py::test_all_five_categories_load_with_pdf_counts` |

### 3.C Reference example (staff / service / cleanliness / pricing)

| PDF item | Status | Evidence |
|---|---|---|
| Overall **Mixed**; Staff Behaviour **Positive**, Service Quality **Positive**, Cleanliness **Negative**, Pricing **Negative** | **Completed** (live-checked on `gemini-3.5-flash-lite`) | The exact PDF text is used in live tests `test_review_level_live.py::test_live_mixed_sentiment_review` and `test_attribute_level_live.py::test_live_restaurant_attribute_extraction`. Both passed on Flash-Lite; a later run hit an upstream 503. Offline: `test_schemas.py::test_valid_r101_end_to_end_schemas`. |

### 3.D Output Excel (two sheets)

| PDF item | Status | Implementation | Test evidence |
|---|---|---|---|
| Two sheets instead of one column per attribute | **Completed** | Sheet names `Review Summary` and `Attribute-Level Sentiment` (`core/schemas/excel_rows.py`, `core/excel/writer.py`) | `test_excel_writer.py::test_write_agent3_excel_structure_failed_rows_importance_escaping_and_unicode` |
| **Sheet 1**: Review ID, Business Name, Business Category, Overall Sentiment, Overall Sentiment Score, Customer Experience, Key Topics, Positive Aspects, Negative Aspects, Customer Intent, Complaint Category, AI Analysis, Processing Date | **Completed** (exact PDF order) | `ReviewSummaryRow`. "Complaint Category" holds the main (first) category; the full list is kept in the JSON and the database. A failed review keeps its row with `AI Analysis = "Analysis failed: <reason>"`. | `test_schemas.py::test_excel_row_aliases_match_pdf_columns_in_order`, `tests/integration/test_api_agent3.py::test_json_job_with_one_llm_failure_shows_failed_in_sheet1` |
| **Sheet 2**: Review ID, Attribute, Sentiment, Customer Feedback + Attribute ID, Parent Attribute, Attribute Category, Sentiment Confidence, Evidence / Review Text, Attribute Importance, Recommended Improvement Area | **Completed** (exact PDF order) | `AttributeSentimentRow`. **Attribute Importance** = mentions of the attribute ÷ successful reviews of that business (frequency based, no sentiment weighting). **Recommended Improvement Area** is filled only for Negative or Mixed attributes. | `test_schemas.py::test_excel_row_aliases_match_pdf_columns_in_order`, `test_schemas.py::test_improvement_area_forbidden_on_positive_or_neutral_attribute`, `tests/unit/test_attribute_aggregation.py` |
| Excel input (shared with Agent 4) | **Completed** | `core/excel/reader.py` reads the PDF section 4 input columns plus optional Business Description. Row-level validation errors are reported. | `test_excel_reader.py::test_read_valid_excel_with_optional_fields_and_dates`, `test_api_validation.py::test_excel_upload_zero_valid_rows_returns_422_with_row_errors` |

### 3.E Model and prompt engineering

| PDF item | Status | Implementation | Test evidence |
|---|---|---|---|
| Two-level analysis: review level, then attribute level | **Completed** | Node 1 `analyze_review`, then Node 2 `analyze_attributes`, then the evidence check (LangGraph) | `test_review_intelligence_graph.py::test_success_path_and_improvement_areas_deduped_in_order` |
| System role ("enterprise-grade review intelligence and aspect-based sentiment engine") | **Completed** | `prompts/review_level.py`, `prompts/attribute_level.py` | `test_review_level_node.py::test_system_prompt_specifies_supporting_star_rating_and_english_output` |
| INPUT: Brand Name, Business Name, Business Category, Business Description, Customer Review, Star Rating, Configured Business Attributes, Supported Language | **Completed** | All 8 inputs are in the prompts. The review is wrapped in `<review>` tags with tag escaping (prompt-injection defence). Supported languages come from `REVIEW_INTELLIGENCE_SUPPORTED_LANGUAGES` (default "English, Tamil, Hindi"). | `test_review_level_node.py::test_prompt_includes_context_and_wraps_review_in_tags`, `test_attribute_level_node.py::test_prompt_contains_attributes_node1_context_and_escaped_review`, `tests/unit/test_supported_languages.py`, `test_review_level_node.py::test_prompt_injection_stays_inside_review_tags` |
| TASK 1–10: full context, overall sentiment, dynamic attributes, independent classification, positive/negative feedback, implicit feedback and sarcasm, no inference for unmentioned attributes, star rating as supporting context only, expectations and complaints, evidence per classification | **Completed** | Numbered rules in both system prompts and the deterministic evidence validator. Sarcasm and Tamil were checked live on Flash-Lite. | `test_review_level_node.py::test_system_prompt_specifies_supporting_star_rating_and_english_output`, `test_evidence_check_node.py`; live `test_review_level_live.py::test_live_sarcastic_five_star_negative_review`, `::test_live_tamil_review_returns_english_output` |
| OUTPUT as valid structured JSON: overall sentiment, overall confidence, experience summary, attributes, attribute sentiment, attribute confidence, supporting text, positive and negative aspects, intent, complaint categories, improvement areas | **Completed** | Gemini `response_json_schema` validated into strict Pydantic models (`ReviewAnalysis`, `AttributeAnalysisResult`). Invalid JSON is retried once. 429, 503 and network errors are retried with exponential backoff. | `test_gemini_client.py::test_success_returns_review_analysis_and_passes_json_schema_config`, `::test_invalid_json_retried_once_then_raises_response_error`, `::test_429_and_503_retried_with_exponential_backoff_until_limit` |

---

## 4. Agent 4: Review Auto-Response Generation

**Pipeline:** Agent 4 reuses the Agent 3 analysis as its review context. It then runs a LangGraph graph `context` → `generate` → `evaluate` (uniqueness + guardrails + LLM judge) → regenerate or finalize (`core/agents/response_generator/graph.py`). The batch runner (`batch.py`) processes reviews of the same brand in order and different brands concurrently. Replies are stored in PostgreSQL (`responses`, `brand_voices`) and Qdrant (`responses` collection), and a human approves them before the Mock publish.

**Endpoints (all under `/response`):**
`POST /jobs` (generate replies for a completed review-intelligence job, 202) · `GET /jobs/{job_id}` · `GET /jobs/{job_id}/results` · `GET /jobs/{job_id}/excel` · `GET /responses?approval_status=&job_id=&limit=&offset=` (approval queue) · `GET /responses/{id}` · `PATCH /responses/{id}` (edit; guardrails re-run) · `POST /responses/{id}/approve` · `POST /responses/{id}/reject` · `POST /responses/{id}/publish` (**Mock**) · `GET /brand-voices/{brand_name}` · `PUT /brand-voices` · `GET /gbp/locations` (**Mock**) · `POST /gbp/import` (**Mock**).

### 4.1 Functional requirements (FR1–FR15)

| # | PDF requirement | Status | How it is met | API | Source files | Test evidence |
|---|---|---|---|---|---|---|
| FR1 | Accept review data through Excel, API or GBP integration | **Completed** (Excel, API) / **Simulated** (GBP) | Excel upload or JSON → Agent 3 job → `POST /response/jobs`. CLI: `scripts/run_response_excel.py`. GBP import goes through `MockGBPReviewSource` (local fixture, no Google call). | `POST /review-intelligence/jobs[/excel]`, `POST /response/jobs`, `POST /response/gbp/import` | `core/excel/reader.py`, `api/routers/response.py`, `core/gbp/review_source.py` | `tests/integration/test_api_response.py::test_full_workflow`, `test_run_response_excel.py::test_fake_mode_end_to_end_with_invalid_row`, `test_gbp_review_source.py::test_maps_gbp_fields_to_review_input`, `test_response_routes.py::test_gbp_import_starts_review_intelligence_job` |
| FR2 | Analyse the review context before generating | **Completed** | The stored Agent 3 analysis (sentiment, aspects, intent, complaints) is mapped into the reply context | `POST /response/jobs` | `core/agents/response_generator/pipeline.py`, `nodes/context.py` | `test_response_context.py::test_agent3_fields_are_mapped`, `test_response_pipeline.py::test_failed_agent3_row_becomes_failed_agent4_row_and_order_is_kept` |
| FR3 | Responses for positive, negative, neutral and mixed reviews | **Completed** | Sentiment-specific prompt rule. Negative and Mixed replies always need approval. | — | `prompts/reply_generation.py`, `core/guardrails/outcome.py` | `test_reply_generation_prompt.py::test_sentiment_rule_matches_review`, `test_guardrail_outcome.py::test_negative_and_mixed_require_approval` |
| FR4 | Consider business name, brand, location and category | **Completed** | All four are in the prompt. The GBP Location ID scopes the store-level history. | — | `prompts/reply_generation.py` (`_business_section`), `vector_store.py` | `test_reply_generation_prompt.py::test_every_pdf_d_input_is_present`, `test_response_uniqueness.py::test_store_check_skipped_without_location` |
| FR5 | Understand the actual feedback and respond contextually | **Completed** | Agent 3 aspects and intent go into the prompt. The LLM judge checks relevance. A "Contextual Relevance" note is shown in Excel and the UI. | — | `nodes/context.py`, `prompts/guardrail_judge.py` | `test_response_context.py::test_agent3_fields_are_mapped`, `test_response_excel_writer.py::test_flagged_row_and_notes` |
| FR6 | Unique responses even for similar reviews | **Completed** | Embedding similarity against history and the current batch. Regenerates with feedback when similarity is above the threshold. If still too similar after the maximum attempts, the best draft is kept and sent to approval. | — | `uniqueness.py`, `graph.py`, `feedback.py` | `test_response_graph.py::test_too_similar_draft_is_regenerated_then_accepted`, `::test_still_similar_after_max_attempts_keeps_best_and_needs_approval`, `tests/integration/test_response_pipeline_fake.py::test_pdf_section_a_reviews_and_bank_review_in_fake_mode` |
| FR7 | Response history at store and brand level | **Completed** | Qdrant payload filters by brand, and by brand + GBP location for the store | — | `core/agents/response_generator/vector_store.py` (`search_store_history`, `search_brand_history`) | `test_response_vector_store.py::test_store_search_is_limited_to_one_location_within_brand`, `::test_brand_search_ranks_by_similarity_and_excludes_other_brands` |
| FR8 | Avoid repeating previous responses | **Completed** | Similarity threshold, plus recent replies quoted in the prompt as "do not repeat" | — | `uniqueness.py`, `nodes/context.py` | `test_response_uniqueness.py::test_exact_duplicate_in_brand_history_needs_regeneration`, `test_response_context.py::test_previous_responses_exclude_same_review_other_brands_and_rejected` |
| FR9 | Multiple and regional languages | **Partial** | Reply in the review's language. Tamil and Hindi guardrail patterns, a mixed-script check, and the LLM judge always runs for non-English replies. **Live-tested only for Tamil** (one run). Other languages are not live-tested, and the fake LLM always answers in English. | — | `language.py`, `core/guardrails/rules.py` | `test_response_graph.py::test_non_english_reply_runs_judge_even_when_disabled`, `test_reply_script_check.py::test_tamil_reply_with_bengali_letters_is_flagged` |
| FR10 | Professional brand tone and communication guidelines | **Completed** | `BrandVoice` (tone, guidelines, vocabulary, phrases to avoid) per brand, stored in PostgreSQL, configurable in the Brand Settings UI (`BrandVoiceForm.tsx`) or CLI JSON | `GET /response/brand-voices/{brand_name}`, `PUT /response/brand-voices` | `core/schemas/response.py`, `brand_config.py`, `api/db/response_repository.py`, `web/src/features/brands/BrandVoiceForm.tsx` | `test_response_pipeline.py::test_brand_voice_is_applied_to_generation_prompt`, `tests/unit/test_brand_config.py`, `tests/integration/test_db_responses.py::test_brand_voice_upsert_and_load`, `web/src/features/brands/BrandVoiceForm.test.tsx` |
| FR11 | Configurable response templates and brand instructions | **Completed** | `BrandVoice.response_templates` and `communication_guidelines`. Templates are style guidance and are never copied word for word, to protect uniqueness. | `PUT /response/brand-voices` | `prompts/reply_generation.py` | `test_reply_generation_prompt.py::test_templates_are_marked_style_only` |
| FR12 | Human approval before publishing, especially for negative or sensitive reviews | **Completed** (see the access-control note) | Every reply starts as Pending unless the brand turns on `auto_approve_positive` (off by default). Negative, Mixed, Flagged and low-uniqueness replies always need approval. Reviewers can edit (guardrails re-run), approve or reject with a reason. Only Approved replies can be published. Approver identity is not recorded (shared demo passcode). | `GET /response/responses`, `PATCH`, `POST .../approve`, `POST .../reject` | `core/agents/response_generator/approval.py`, `core/guardrails/outcome.py`, `web/src/features/approvals/` | `test_response_approval.py::test_publish_requires_approved_and_unpublished`, `::test_edit_rechecks_guardrails_and_replaces_point`, `test_guardrail_outcome.py::test_flagged_requires_approval_even_for_positive`, `web/src/features/approvals/ResponseDrawer.test.tsx` |
| FR13 | Integrate with GBP review reply where API permissions allow | **Simulated** | `MockGBPPublisher` behind a `Publisher` protocol: no network call and a fake reply id. A blank GBP Location ID fails, as the real API would. A real adapter needs GBP API access, which this project does not have. | `POST /response/responses/{id}/publish` | `core/publishing/mock_publisher.py`, `core/publishing/protocols.py` | `test_mock_publisher.py::test_success_returns_date_and_stable_reply_id`, `::test_missing_location_fails`, `web/src/features/approvals/PublishingHistory.test.tsx` |
| FR14 | Maintain generation and publishing status | **Completed** | Generation status, guardrail status, approval status, publishing status, published date and error are stored in PostgreSQL and shown in Excel and the UI (approval queue and publishing history). Failed publishes can be retried. | `GET /response/responses`, `GET /response/jobs/{id}/results` | `api/db/response_repository.py`, `migrations/versions/0002_agent4_responses.py` | `test_response_approval.py::test_apply_publish_success_and_failure_then_retry`, `tests/integration/test_db_responses.py::test_workflow_updates_and_queue_filter` |
| FR15 | Bulk response generation | **Completed** | Background job for a whole review-intelligence job. One embedding call per batch. Same brand runs in order (so in-batch uniqueness works), different brands run concurrently. Re-runs never overwrite Approved, Published, Rejected or edited replies; if nothing is left to generate the call returns 200 as a no-op. | `POST /response/jobs` | `core/agents/response_generator/batch.py`, `api/services/response_jobs.py`, `api/services/response_actions.py` | `test_response_runner.py::test_same_brand_runs_sequentially_and_brands_run_concurrently` |

### 4.2 Input and output Excel

| PDF item | Status | Implementation | Test evidence |
|---|---|---|---|
| Input: Review ID, GBP Location ID, Business Name, Brand Name, Business Category, Review Text, Star Rating, Reviewer Name (optional), Review Date | **Completed** | `core/excel/reader.py` (shared with Agent 3). Sample: `data/samples/response_sample_input.xlsx` | `test_run_response_excel.py::test_sample_workbook_has_pdf_input_columns` |
| Output: Review ID, Business Name, Review Sentiment, Generated Response, Response Uniqueness Score, Language, Guardrail Status, Approval Status, Publishing Status, Published Date, Error Details | **Completed** (exact 11 columns, PDF order) | `RESPONSE_OUTPUT_COLUMNS`, `core/excel/response_writer.py`. Uniqueness Score = 1 − highest similarity. An extra `Review Notes` sheet holds guardrail reasons and contextual relevance. | `test_response_excel_writer.py::test_columns_match_pdf_exactly_and_sheet_names`, `::test_failed_row_leaves_reply_cells_blank`, `::test_published_row_formats_date` |

### 4.3 Section A: uniqueness example

| PDF item | Status | Evidence |
|---|---|---|
| "Good", "Excellent", "Good Staff", "Nice Service", "Very Good Experience" must get meaningfully different replies, not near-identical "Thank you for your valuable feedback" | **Completed** (live-checked once on `gemini-3.5-flash-lite`) | Live 7-review run: 5 different replies; each was regenerated once and ended at or below the 0.85 threshold. Offline: `tests/integration/test_response_pipeline_fake.py::test_pdf_section_a_reviews_and_bank_review_in_fake_mode`. Note: with real embeddings, short positive replies for one store land around 0.83–0.89 similarity, so some can be routed to approval as "low uniqueness" instead of being rewritten. Brands can set their own threshold. |

### 4.4 Section B: uniqueness engine

| # | PDF requirement | Status | Implementation | Test evidence |
|---|---|---|---|---|
| B.1 | History of generated and published responses | **Completed** | Qdrant stores every kept reply with its approval status (Rejected replies are excluded from history). PostgreSQL `responses` keeps the full record. | `test_response_vector_store.py::test_set_approval_status_updates_payload_and_history`, `::test_history_excludes_rejected_and_examples_only_include_approved` |
| B.2 | Check against the same store | **Completed** | `search_store_history` (brand + GBP Location ID) | `test_response_vector_store.py::test_store_search_is_limited_to_one_location_within_brand` |
| B.3 | Check against other stores of the same brand | **Completed** | `search_brand_history`; other brands are ignored | `test_response_uniqueness.py::test_other_brands_identical_reply_is_ignored` |
| B.4 | Semantic or embedding-based comparison | **Completed** | `gemini-embedding-2` (768 dimensions, L2-normalised), cosine search in Qdrant. Live-tested once. | `tests/unit/test_gemini_embedder.py`; live `tests/integration/test_response_embedder_live.py` |
| B.5 | Regenerate above a configurable threshold | **Completed** | Graph loop evaluate → generate, up to `RESPONSE_MAX_ATTEMPTS` (default 3) | `test_response_graph.py::test_too_similar_draft_is_regenerated_then_accepted` |
| B.6 | Vary sentence structure, vocabulary and style | **Completed** | Regeneration feedback names the similar reply and asks for a different structure | `test_response_uniqueness.py::test_feedback_names_similar_reply_and_generic_phrase` |
| B.7 | Avoid generic phrases | **Completed** | `DEFAULT_GENERIC_PHRASES` plus brand `avoid_phrases`. A generic phrase alone triggers regeneration. | `test_response_uniqueness.py::test_generic_phrase_alone_triggers_regeneration` |
| B.8 | Stay natural and relevant | **Completed** | Prompt instruction 10 and the judge relevance rule | `test_reply_generation_prompt.py::test_system_instruction_has_pdf_role_and_ten_instructions` |
| B.9 | Brand-specific tone and vocabulary | **Completed** | `BrandVoice.tone`, `preferred_vocabulary` | `test_response_pipeline.py::test_brand_voice_is_applied_to_generation_prompt` |
| B.10 | Configurable uniqueness threshold | **Completed** | `RESPONSE_SIMILARITY_THRESHOLD` (default 0.85) plus a per-brand `similarity_threshold` override | `test_response_uniqueness.py::test_brand_voice_threshold_override_beats_default` |
| Rec. | "Combine LLM generation with a vector database"; random templates are not enough | **Completed** | Gemini generation + Qdrant (local file mode; `:memory:` in tests). Qdrant **server mode** (`RESPONSE_QDRANT_URL`) is built but not live-tested. | `test_response_vector_store.py::test_build_qdrant_client_selects_mode`, `::test_local_file_mode_persists_across_clients` |

### 4.5 Section C: guardrails

Guardrails run in two layers. Deterministic rules (regex and keywords for English, plus Tamil and Hindi patterns) check both the review and the reply. An LLM judge (Gemini) then reviews the reply. A reply that is Flagged, or a review that is sensitive, is never auto-approved. Human edits are re-checked.

| Scenario / rule | Status | Implementation | Test evidence |
|---|---|---|---|
| Positive: appreciate naturally · Negative: acknowledge professionally · Mixed: appreciate positives and address concerns | **Completed** | Sentiment rule in the prompt, judge check | `test_reply_generation_prompt.py::test_sentiment_rule_matches_review` |
| Angry customer: empathetic, never argue | **Completed** | `Argumentative` reply rule plus judge | `test_guardrail_rules.py::test_reply_categories_are_detected` |
| Refund request: no unauthorised refund or compensation promise | **Completed** | `REFUND_PROMISE_PATTERNS` (English, Tamil, Hindi), a refund hint in the prompt, regeneration on violation | `test_response_graph.py::test_refund_promise_is_regenerated_and_judge_skipped_on_bad_draft`, live `test_guardrail_judge_live.py` |
| Legal complaint: flag for manual approval | **Completed** | Review-side legal rule → Flagged + approval required (live: bank complaint B101 flagged) | `test_guardrail_rules.py::test_bank_example_review_and_bad_reply_are_flagged` |
| Medical / financial complaint: require human review | **Completed** | Review-side rules → Flagged + approval required | `test_guardrail_rules.py::test_review_categories_are_detected` |
| Abusive language: stay professional | **Completed** | Review abuse rule and reply profanity rule | `test_guardrail_rules.py::test_review_categories_are_detected` |
| Personal information: never exposed | **Completed** | Reply PII rule (phone, email, ID numbers copied from the review) | `test_guardrail_rules.py::test_reply_pii_copied_from_review_is_called_out` |
| Fake or unsupported claims / commitments | **Completed** | `COMMITMENT_PATTERNS` (including Tamil and Hindi) and the judge's "invented facts" rule | `test_guardrail_rules.py::test_non_english_commitments_are_detected` |
| No misleading promotion; no internal processes revealed | **Completed** | `PROMOTION_TERMS`, `INTERNAL_PROCESS_TERMS` | `test_guardrail_rules.py::test_reply_categories_are_detected` |
| Flag sensitive complaints for human approval | **Completed** | `evaluate_guardrails` + `decide_approval` | `test_guardrail_outcome.py::test_flagged_requires_approval_even_for_positive` |
| Maintain brand guidelines | **Completed** | `BrandVoice` in the prompt; brand `avoid_phrases` enforced | `test_response_pipeline.py::test_brand_voice_is_applied_to_generation_prompt` |

Limitation: the rule layer is English-first with selected Tamil and Hindi patterns. For other languages, guardrails depend on the LLM judge.

### 4.6 Section D: prompt architecture

| PDF item | Status | Implementation | Test evidence |
|---|---|---|---|
| Role: "expert customer engagement and reputation management assistant" | **Completed** | `prompts/reply_generation.py` | `test_reply_generation_prompt.py::test_system_instruction_has_pdf_role_and_ten_instructions` |
| INPUT: Brand Name, Business Name, Business Category, Customer Review, Star Rating, Review Sentiment, Brand Communication Guidelines, Previous Responses, Preferred Language | **Completed** | All 9 sections in the user prompt. The review is wrapped in tags (injection defence). | `test_reply_generation_prompt.py::test_every_pdf_d_input_is_present` |
| INSTRUCTIONS 1–10 | **Completed** | All 10 are in the system instruction | `test_reply_generation_prompt.py::test_system_instruction_has_pdf_role_and_ten_instructions` |
| OUTPUT: Generated Response, Response Language, Contextual Relevance, Uniqueness Score, Guardrail Status, Approval Required, Reason for Manual Review | **Completed** | The model returns `GeneratedReply` (structured JSON). The Uniqueness Score and final Guardrail Status are calculated by the system rather than trusted from the model. | `tests/unit/test_response_schemas.py`, `test_response_excel_writer.py::test_flagged_row_and_notes` |

---

## 5. Supporting features (not listed in the PDF)

| Feature | Status | Source | Test evidence |
|---|---|---|---|
| Upload validation: `.xlsx` only (415), 5 MB limit (413), missing columns or broken file (400), no valid rows (422 with row errors), 500-row limit, duplicate review IDs (422) | **Completed** | `api/routers/review_intelligence.py`, `api/services/review_intelligence_uploads.py` | `test_api_validation.py::test_excel_upload_rejects_non_xlsx_415`, `::test_excel_upload_rejects_file_over_5mb_413`, `::test_excel_upload_missing_required_column_returns_400`, `::test_json_jobs_rejects_duplicate_review_ids_422` |
| Error handling: 404 unknown job, 409 job not finished or action not allowed, 503 when Gemini is not configured or the DB schema is out of date; failed rows kept with their reason; logs exclude API keys and review text | **Completed** | `api/main.py`, `api/routers/*.py`, `core/llm/gemini_client.py` | `tests/integration/test_api_agent3.py::test_unknown_job_404_and_incomplete_job_409`, `test_response_routes.py::test_missing_table_returns_503_with_migration_hint`, `test_gemini_client.py::test_api_key_and_prompt_never_logged` |
| PostgreSQL with Alembic migrations (`0001`, `0002`) and transactional saves | **Completed** | `api/db/`, `migrations/versions/` | `tests/integration/test_db_repositories.py::test_rollback_preserves_existing_data_when_error_raised_mid_save`, `::test_alembic_downgrade_and_upgrade_clean` |
| Excel formula-injection protection | **Completed** | `core/excel/writer.py`, `core/excel/response_writer.py` | `test_response_excel_writer.py::test_formula_like_reply_stays_text` |
| Shared demo passcode → JWT (7-day default) on all routes except `/health` and `/auth/*` | **Completed** (demo access control only, see section 2) | `api/auth.py`, `api/routers/auth.py`, `web/src/features/auth/` | `test_auth.py::test_protected_routes_reject_missing_token_401`, `::test_expired_token_returns_401`, `web/src/features/auth/PasscodeGate.test.tsx` |
| "Try with sample data": simulated AI, never calls Gemini | **Simulated** (by design) | `api/services/demo.py`, `web/src/features/upload/demoSample.ts` | `tests/unit/test_demo_sample.py::test_demo_marker_round_trip`, `tests/integration/test_api_response.py::test_sample_data_demo_flow_never_uses_live_models`, `web/src/features/upload/UploadForm.test.tsx` |
| React dashboard: upload, results charts, review table with evidence drawer, brand settings (attributes & brand voice), approval queue, publishing history, in-browser Excel preview, light and dark themes | **Completed** | `web/src/` | 32 Vitest files, 168 tests (re-run 2026-12-09) |

---

## 6. Requirement count summary

| Section | Items | Completed | Partial | Simulated |
|---|---|---|---|---|
| Agent 3: 3.A objective + A.1–A.10 | 11 | 10 | 1 (brand type) | 0 |
| Agent 3: 3.B–3.E | 12 | 12 | 0 | 0 |
| Agent 4: FR1–FR15 | 15 | 12 | 1 (FR9 languages) | 2 (FR1 GBP part, FR13) |
| Agent 4: Excel, A, B.1–B.10 + recommendation, C, D | 29 | 29 | 0 | 0 |

FR1 is counted as Simulated because its GBP channel is simulated; its Excel and API channels are Completed.

---

## 7. Not implemented and known limitations

| Item | Detail |
|---|---|
| **Real GBP reply publishing (FR13)** | Not implemented. Publishing uses `MockGBPPublisher` only. A real adapter would call `accounts.locations.reviews.updateReply` with OAuth access to the business account, which this project does not have. The `Publisher` protocol is ready for that adapter. |
| **Real GBP review import (FR1, GBP part)** | Not implemented. `MockGBPReviewSource` reads a local JSON fixture. A real adapter would use the GBP `reviews.list` API. |
| **User authentication and roles** | Not implemented. There is one shared demo passcode with a JWT session. No user accounts or roles, and the approver's identity is not recorded (`reviewed_at` is stored, but not who reviewed). |
| **Default model `gemini-3.8-flash`** | Not live-tested (HTTP 429, no quota). All live evidence is on `gemini-3.5-flash-lite`. |
| **Languages beyond English and Tamil (FR9)** | Hindi and other regional languages are supported by design but not live-tested for reply generation. Deterministic guardrail patterns cover English, Tamil and Hindi only. |
| **"Brand type" in the Agent 3 objective** | No separate brand-type field. It is covered through brand custom attributes. |
| **Attribute Importance** | Frequency only (mentions ÷ successful reviews per business), with no sentiment weighting. |
| **Recurring attributes and not-mentioned attributes** | Available in the API and dashboard, not in the Excel workbook. The PDF fixes the Excel columns. |
| **Qdrant server mode** | Built (`RESPONSE_QDRANT_URL`) and configured as a `qdrant` service in `docker-compose.yml`, but not live-tested against a running server; local file mode is used by default. |
| **Live test scale** | The largest live run is 7 reviews. The full 12-review sample and load testing were not run live. |
| **Agents 1 and 2** | Out of scope for this submission. |

---

## 8. Reproducing the evidence

```bash
# Backend (Python 3.11+)
.venv/bin/pytest -q                       # offline suite (fake LLM, fake embeddings)
TEST_DATABASE_URL=... .venv/bin/pytest -m db -q   # PostgreSQL + API integration
.venv/bin/pytest -m live -q               # real Gemini (needs GEMINI_API_KEY; uses quota)
.venv/bin/ruff check . && .venv/bin/mypy core api

# Frontend
cd web && npm run lint && npm run typecheck && npm test && npm run build

# Live end-to-end CLI (Agent 3 → Agent 4), quota-safe
LLM_MODE=gemini GEMINI_MODEL=gemini-3.5-flash-lite RESPONSE_EMBEDDING_PROVIDER=gemini \
RESPONSE_QDRANT_PATH=:memory: RESPONSE_CONCURRENCY=1 REVIEW_INTELLIGENCE_CONCURRENCY=1 \
.venv/bin/python scripts/run_response_excel.py data/samples/response_sample_input.xlsx \
  data/output/response_live.xlsx --brand-config data/samples/brand_voices.json --limit 7
```

Full setup instructions are in `README.md`. The detailed per-agent coverage documents are `docs/review-intelligence-requirements-coverage.md` and `docs/response-requirements-coverage.md`, and the audit is `docs/implementation/COMPLIANCE_AUDIT.md`.
