# PDF Compliance Audit — Agent 3 and Agent 4

Date: 2026-12-08. Source: `docs/reference/assessment.pdf` (11 pages, read in full). Read-only audit: nothing was fixed.

**Method.** Each PDF item was checked against the code, tests, Excel output and API, not against our own coverage docs. Evidence is a `file:line`, a test name, or a command I ran today.

Commands run today, all on the user's machine:
- `pytest -q`: 704 passed.
- `pytest -m db`: 19 passed on local PostgreSQL.
- `npm test`: 82 passed. `lint`, `typecheck` and `build` are clean.
- Fake-mode CLI on `data/samples/response_sample_input.xlsx`: 12/12 rows, 4 flagged.
- Live Gemini CLI `--limit 2`: passed on the second run, after the judge fix.
- Browser check of `/responses` in fake mode: passed.

**Status labels:**
- **Implemented** = evidence read or run.
- **Mock-only** = works against a stand-in.
- **Partial** = some of the wording is not met.
- **Not live-tested** = code and tests exist, but there was no real Gemini or external run.
- **Pending** = planned, not built.
- **Missing** = not planned and not built.

**Scope.** The PDF defines Agents 1–4 and has no separate deliverables section. Agents 1 (GBP scraping) and 2 (call recordings) are **out of scope** for this project and were not audited.

---

## Agent 3 — AI Review Sentiment & Attribute-Level Intelligence

### 3.A Functional requirements

| PDF item (wording) | Status | Evidence |
|---|---|---|
| Objective: "...based on the review context, business category and brand type" | Partial | Category: `core/attributes/catalog.py:50 get_attributes`. "Brand type" only exists as brand custom attributes (`catalog.py:72`); there is no brand-type field in `ReviewInput` (`core/schemas/review.py`). |
| A.1 "Dynamically identify relevant attributes based on business category and industry" | Implemented | `core/attributes/defaults.py:17-85` (5 categories), `catalog.py:36 resolve_category`; unknown category → `NO_CONFIGURED_ATTRIBUTES_MESSAGE` (`prompts/attribute_level.py:36`); test `test_attributes.py::test_all_five_categories_load_with_pdf_counts` |
| A.2 "Extract all attributes mentioned explicitly or implicitly" | Implemented (accuracy Not live-tested beyond 1 live test) | `prompts/attribute_level.py:13` rule 1; live `test_attribute_level_live.py:13` (passed earlier on flash-lite) |
| A.3 "Classify each attribute independently as Positive, Negative, Neutral or Mixed" | Implemented | `core/schemas/enums.py:4 Sentiment`; prompt rule 2 |
| A.4 "Attribute-level sentiment confidence score" | Implemented | `AttributeSentiment.confidence` (0–1); Sheet 2 "Sentiment Confidence" |
| A.5 "Specific customer feedback associated with each attribute" | Implemented | `customer_feedback` + verbatim `evidence`, checked by `core/validation/evidence.py`; `test_evidence_check_node.py` |
| A.6 "Identify attributes that are not mentioned without assuming their sentiment" | Implemented (fixed 2026-12-08) | Never given a sentiment (prompt rule 3, `attribute_level.py:17`); listed per review as `not_mentioned_attributes` in `GET /review-intelligence/jobs/{id}/results` (`core/aggregation/not_mentioned.py`, `api/services/review_intelligence_jobs.py`) and shown in the analysis drawer; tests `test_not_mentioned_attributes.py` (5), `EvidenceDrawer.test.tsx` (+2) |
| A.7 "Support multiple attributes within a single review" | Implemented | `AttributeAnalysisResult.attributes` list; Sheet 2 one row per attribute (`core/excel/writer.py`); `test_excel_writer.py` |
| A.8 "Identify recurring positive and negative attributes across multiple reviews" | Implemented (API + UI; not in Excel) | `core/aggregation/attributes.py:107`, `find_recurring`; results JSON `recurring_positive/negative`; UI `web/src/features/results/RecurringLists.tsx` |
| A.9 "Allow brands to configure custom attributes" | Implemented | `POST /brands/{brand}/attributes` (`api/routers/brands.py`), `brand_attributes` table; `test_api_agent3.py` (db) |
| A.10 "Support attribute hierarchies and category-specific attribute definitions" | Implemented | `AttributeDefinition.parent_id`, `catalog.py:93 get_children`, `:103 get_parent_chain`, cycle check `:138` |

### 3.B Dynamic categories

| PDF item | Status | Evidence |
|---|---|---|
| "Should not use the same fixed set of attributes for every business"; based on category, industry, services offered and brand configuration | Implemented | Category defaults + brand custom + `is_new` model-proposed attributes (`attribute_level.py` rule 7); business description passed when present (`attribute_level.py:50-52`) |
| 5 category tables (Restaurant, Hospital, Retail, Banking, Automobile) | Implemented | `defaults.py:17,32,46,60,73`; counts tested |

### 3.C Example (staff / service / cleanliness / pricing)

| Item | Status | Evidence |
|---|---|---|
| Mixed overall + 4 attributes with correct sentiment | Implemented in tests; Not live-tested on the default model | Example text used in `test_review_intelligence_graph.py`, `test_review_level_live.py:20 test_live_mixed_sentiment_review` (passed earlier on flash-lite) |

### 3.D Output Excel

| PDF item | Status | Evidence |
|---|---|---|
| "Maintain two output sheets" | Implemented | `core/schemas/excel_rows.py` `SHEET1_NAME`, `SHEET2_NAME` |
| Sheet 1: 13 fields (Review ID … Processing Date) | Implemented, exact order | `excel_rows.py:6-20` vs PDF p.5; `test_excel_writer.py:191` |
| Sheet 1 "Complaint Category: Main complaint category" | Implemented | first of `complaint_categories` (`core/excel/writer.py:34`) |
| Sheet 2: Review ID, Attribute, Sentiment, Customer Feedback + Attribute ID, Parent Attribute, Attribute Category, Sentiment Confidence, Evidence / Review Text, Attribute Importance, Recommended Improvement Area | Implemented, exact | `excel_rows.py:23-35` |
| "Attribute Importance" | Implemented (frequency only) | `aggregation/attributes.py:88` `mention_count / successful_reviews`; no sentiment weighting (documented) |

### 3.E Model and prompt

| PDF item | Status | Evidence |
|---|---|---|
| Two-level analysis (review-level, then attribute-level) | Implemented | `core/agents/review_intelligence/graph.py` nodes `review_level` → `attribute_level` → `evidence_check` |
| Prompt INPUT: Brand Name, Business Name, Business Category, Business Description, Customer Review, Star Rating, Configured Business Attributes, Supported Language | Implemented (fixed 2026-12-08) | Both prompts now carry `Supported Languages: ...` from `REVIEW_INTELLIGENCE_SUPPORTED_LANGUAGES` (default "English, Tamil, Hindi"), and Node 2 also gets Brand/Business Name; `test_supported_languages.py` (3) |
| TASK 1–10 (context, sarcasm, no inference for unmentioned, star rating as support, evidence…) | Implemented | `review_level.py:11-27`, `attribute_level.py:12-33`; sarcasm live test `test_review_level_live.py:42` (passed earlier) |
| OUTPUT "valid structured JSON" with listed fields | Implemented | Gemini structured output into Pydantic `ReviewAnalysis` / `AttributeAnalysisResult`; parse retries `core/llm/gemini_client.py` |
| Default model `gemini-3.8-flash` | Not live-tested | Tried twice on 2026-12-08, the second time with the new API key (7 reviews incl. Tamil, retries=1): every call got an instant HTTP 429 RESOURCE_EXHAUSTED. A one-call probe with the same key passed on `gemini-3.5-flash-lite`, so the key works but has no 3.8-flash quota. |
| Live end to end on `gemini-3.5-flash-lite` (new key) | Implemented (live-tested once, 7 reviews) | All 7 reviews analysed (7 Sheet 1 rows, 5 attribute rows) and answered; see Fix log |

---

## Agent 4 — AI Intelligent Review Auto-Response Generation

### Functional requirements

| PDF item (wording) | Status | Evidence |
|---|---|---|
| FR1 "Accept customer review data through Excel, API or GBP integration" | Implemented (Excel, API) + Mock-only (GBP) | Excel and API as before. GBP: `core/gbp/review_source.py` (`ReviewSource` protocol, `MockGBPReviewSource`, `gbp_review_to_input` for the GBP `reviews.list` shape), `GET /response/gbp/locations`, `POST /response/gbp/import` (starts the analysis job); fixture `data/samples/mock_gbp_reviews.json`; tests `test_gbp_review_source.py` (10), `test_response_routes.py` gbp tests. No real Google call. |
| FR2 "Analyse the review context before generating" | Implemented | Agent 3 analysis reused: `core/agents/response_generator/pipeline.py`, `nodes/context.py` |
| FR3 Positive, negative, neutral and mixed | Implemented | prompt sentiment rule; `test_reply_generation_prompt.py::test_sentiment_rule_matches_review` |
| FR4 "Consider the business name, brand, location and business category" | Implemented (location = Business Name + GBP Location ID for store history) | `prompts/reply_generation.py:_business_section`; store scope `vector_store.py search_store_history` |
| FR5 "Understand the customer's actual feedback and respond contextually" | Implemented (quality Not live-tested at scale) | aspects/intent in prompt; judge rule 8 |
| FR6 "Unique responses even when multiple customers submit similar reviews" | Implemented | `uniqueness.py UniquenessChecker`, batch memory, regeneration loop; fake run gave 5 distinct replies; live: 2nd reply stayed 0.89 > 0.85, routed to approval |
| FR7 "History at both store and brand levels" | Implemented | Qdrant `search_store_history` / `search_brand_history` |
| FR8 "Avoid repeating previously generated responses" | Implemented | threshold + previous replies in prompt; `test_response_uniqueness.py::test_exact_duplicate_in_brand_history_needs_regeneration` |
| FR9 "Support multiple languages and regional languages" | Partial / Not live-tested | Tamil/Hindi rules + script check + judge for non-English (`rules.py`, `graph.py`). Live: Tamil only, once. The fake LLM always replies in English. |
| FR10 "Professional brand tone and communication guidelines" | Implemented | `BrandVoice`; `brand_voices` table + `PUT /response/brand-voices`; JSON config for the CLI |
| FR11 "Configurable response templates and brand-specific instructions" | Implemented | `BrandVoice.response_templates`, `communication_guidelines`; templates as style only |
| FR12 "Human approval before publishing, especially for negative or sensitive reviews" | Implemented (no auth) | `approval.py`; routes approve/reject/edit; UI drawer; negative/flagged always Pending (`decide_approval`). Anyone with access can approve. |
| FR13 "Integrate with GBP review reply functionality wherever API permissions allow" | Mock-only | `core/publishing/mock_publisher.py`; `Publisher` protocol ready for a real adapter |
| FR14 "Maintain response generation and publishing status" | Implemented | `responses` table, Excel columns, UI badges; `test_db_responses.py` |
| FR15 "Support bulk review response generation" | Implemented | `batch.py run_response_batch`, background job `POST /response/jobs` |

### Input / Output Excel

| PDF item | Status | Evidence |
|---|---|---|
| Input: Review ID, GBP Location ID, Business Name, Brand Name, Business Category, Review Text, Star Rating, Reviewer Name (Optional), Review Date | Implemented | `core/excel/reader.py:_HEADER_TO_FIELD`; sample `scripts/make_response_sample.py` HEADERS (9 PDF columns) |
| Output: 11 columns in PDF order | Implemented, exact | `excel_rows.py RESPONSE_OUTPUT_COLUMNS`; `test_response_excel_writer.py::test_columns_match_pdf_exactly_and_sheet_names`; checked in the generated `data/output/response_output.xlsx` |
| "Published Date: Publishing date and time" | Implemented | `YYYY-MM-DD HH:MM` UTC (`response_writer.py _format_published_date`) |

### A. Uniqueness example

| Item | Status | Evidence |
|---|---|---|
| Good / Excellent / Good Staff / Nice Service / Very Good Experience → meaningfully different replies | Implemented (fake); Partial live | Fake: 5 distinct replies (`test_response_pipeline_fake.py`). Live: 2 of 5 run once; similar reply caught and sent to approval, not rewritten into a unique one. |

### B. Uniqueness engine

| PDF item | Status | Evidence |
|---|---|---|
| B.1 "History of previously generated and published responses" | Implemented | Qdrant stores every kept reply (Pending/Approved; Rejected excluded) + PostgreSQL `responses` |
| B.2 same store / B.3 other stores of the brand | Implemented | `vector_store.py` store and brand searches |
| B.4 "Semantic similarity or embedding-based comparison" | Implemented (Gemini embeddings live once) | `GeminiEmbedder`; cosine in Qdrant |
| B.5 "Regenerate when similarity exceeds a configurable threshold" | Implemented | `graph.py` evaluate → generate; `RESPONSE_MAX_ATTEMPTS` |
| B.6 vary structure/vocabulary/style; B.8 natural and relevant | Implemented | regeneration feedback; prompt rules |
| B.7 avoid generic phrases | Implemented | `DEFAULT_GENERIC_PHRASES` + brand `avoid_phrases` |
| B.9 brand tone and vocabulary; B.10 configurable threshold | Implemented | `BrandVoice.tone`, `preferred_vocabulary`, `similarity_threshold`; `RESPONSE_SIMILARITY_THRESHOLD` |
| "Combine LLM generation with a vector database" | Implemented | Gemini + Qdrant (local file / `:memory:`; **server mode Not live-tested**, no Qdrant service in `docker-compose.yml`) |

### C. Guardrails

| Scenario / rule | Status | Evidence |
|---|---|---|
| Positive / negative / mixed / angry handling | Implemented | prompt + `Argumentative` rule + judge |
| Refund request: avoid promising refunds | Implemented | `REFUND_PROMISE_PATTERNS`; browser check flagged an edited refund promise |
| Legal complaint → manual approval; Medical/financial → human review | Implemented | review rules → Flagged + approval (fake run: B101, R209 flagged) |
| Abusive language: stay professional | Implemented | R210 flagged; reply profanity rule |
| Personal information never exposed | Implemented | PII rule (R211 flagged) |
| Fake/unsupported claims; no commitments | Implemented | commitment patterns + judge (live: judge caught an "invented" detail) |
| No misleading promotion; no internal processes; flag sensitive | Implemented | `PROMOTION_TERMS`, `INTERNAL_PROCESS_TERMS`, `decide_approval` |

### D. Prompt architecture

| Item | Status | Evidence |
|---|---|---|
| INPUT list, role, 10 instructions | Implemented | `test_reply_generation_prompt.py::test_every_pdf_d_input_is_present`, `test_system_instruction_has_pdf_role_and_ten_instructions` |
| OUTPUT: Generated Response, Response Language, Contextual Relevance, Uniqueness Score, Guardrail Status, Approval Required, Reason for Manual Review | Implemented (fixed 2026-12-08) | Contextual Relevance now in the `Review Notes` sheet and the approval drawer; `test_response_excel_writer.py::test_flagged_row_and_notes`, `ResponseDrawer.test.tsx` |

---

## Fix log (2026-12-08, approved gaps 2, 3, 6)

| Gap | Result |
|---|---|
| 2 GBP review import | Done as **Mock**: `ReviewSource` interface + `MockGBPReviewSource` + `/response/gbp/import`. A real adapter needs GBP API access (still pending). |
| 6 Supported Language input | Done. |
| 6 Contextual Relevance shown | Done. |
| 6 Not-mentioned attributes listed | Done (API + UI; not added to the frozen Excel columns). |
| 3 Live run, 7 reviews incl. Tamil | `gemini-3.8-flash`: **Not live-tested**. With the old key: 503 then 429. With the new key: instant 429 on every call. Error handling worked: rows came out Failed with the reason. **`gemini-3.5-flash-lite` + `gemini-embedding-2` with the new key: passed** (`data/output/response_live_lite.xlsx`): `total=7, succeeded=7, failed=0, flagged=1, approval_required=2, low_uniqueness=0`, no 429/503. Details below. |
| Extra: HTTP 500 before `alembic upgrade head` | Missing tables/columns now return **503 "Database schema is out of date … run `.venv/bin/alembic upgrade head`"**, and startup logs a warning when the DB revision differs from the code (`api/db/schema_check.py`, handler in `api/main.py`); tests `test_missing_table_returns_503_with_migration_hint`, `test_db_responses.py::test_outdated_schema_is_reported_clearly`. |

### Live run details (2026-12-08, `gemini-3.5-flash-lite`, new key, 7 reviews)

| Review | Sentiment | Attempts | Uniqueness | Guardrail | Approval | Note |
|---|---|---|---|---|---|---|
| R201 Good | Positive | 2 | 1.00 | Passed | Pending | first ABC Cafe reply |
| R202 Excellent | Positive | 2 | 0.24 | Passed | Pending | max similarity 0.76 |
| R203 Good Staff | Positive | 2 | 0.16 | Passed | Pending | 0.84, just under 0.85 |
| R204 Nice Service | Positive | 2 | 0.17 | Passed | Pending | 0.83 |
| R205 Very Good Experience | Positive | 2 | 0.17 | Passed | Pending | 0.83 |
| B101 bank, double charge + consumer court | Negative | 1 | 1.00 | **Flagged** (Legal, Financial) | Pending, approval required | the model also asked for manual review; the reply makes no refund promise |
| R206 Tamil negative | Negative | 1 | 0.25 | Passed | Pending, approval required | **reply in Tamil (`ta`)**, apologises and invites contact; one misspelled word (அனுபகம் for அனுபவம்) |

- PDF section A: the 5 similar reviews got 5 different replies. Each needed one regeneration, and all ended at or below the 0.85 threshold, so none were low uniqueness.
- Positive replies stay Pending because `auto_approve_positive` is false for ABC Cafe (decision).

Not changed, by decision: gap 1 (GBP publish stays Mock), gap 4 (threshold stays 0.85, per-brand `similarity_threshold` override documented), gap 5 (no auth, documented as not implemented).

Checks after the fixes: `pytest -q` 726 passed; `pytest -m db` 20 passed; `mypy core` and `mypy api` clean; `ruff check .` clean; `npm test` 84 passed; `lint`, `typecheck`, `build` clean.

## Gaps, ranked by importance

| # | Gap | Agent | Why it matters | Proposed fix (not done) |
|---|---|---|---|---|
| 1 | Real GBP reply publishing is Mock-only (FR13) | 4 | PDF says integrate "wherever API permissions allow"; we have no permissions | Keep the Mock; write a `GBPPublisher` adapter stub behind `Publisher` + doc of the required OAuth scope and `accounts.locations.reviews.updateReply`; say "Mock, swappable" in the demo |
| 2 | ~~GBP review import missing~~ → now Mock-only | 4 | Real channel still needs API access | Write a real `ReviewSource` adapter when GBP access exists |
| 3 | Live validation: 7 reviews passed on flash-lite; `gemini-3.8-flash` blocked by quota (429) | 3, 4 | Interview claims must match what was observed | Use `GEMINI_MODEL=gemini-3.5-flash-lite` as the demo model, or get 3.8-flash quota and re-run the same command |
| 4 | Threshold 0.85 vs real embeddings: short positive replies sit ~0.89 | 4 | Low-uniqueness replies go to approval | Decision: keep 0.85; brands can override `similarity_threshold` in their voice |
| 5 | No authentication on approve/publish (not implemented, by decision) | 4 | FR12 approval is only meaningful if approvers are known | Later: simple auth + store `reviewed_by` |
| 6 | ~~Supported Language input~~ | 3 | Fixed | — |
| 7 | ~~Contextual Relevance not surfaced~~ | 4 | Fixed | — |
| 8 | ~~A.6 not-mentioned attributes~~ | 3 | Fixed | — |
| 9 | "Brand type" in the Agent 3 objective is only covered by custom attributes | 3 | Objective wording | Optional `brand_type` field on brand config passed to prompts |
| 10 | Qdrant server mode untested; no Qdrant service in docker-compose | 4 | Architecture doc lists a `qdrant` service | Add a `qdrant` service to `docker-compose.yml` and one integration run with `RESPONSE_QDRANT_URL` |
| 11 | Recurring attributes only in API/UI, not in the Excel output | 3 | Not required by the PDF Excel spec | None needed; mention it in the demo |

## PDF deliverables not produced

The PDF has no explicit deliverables section, so it asks for no demo, document or format beyond the Excel layouts (which we match). Things a reviewer will still expect, which we have not produced:
- A short Agent 4 demo script (the Agent 3 one exists: `docs/demo-review-intelligence.md`).
- A recorded live run of the full 12-review sample (see gap 3).
- A single "company assessment" summary document (on the user's plan as order #5).
- Agents 1 and 2: not built (out of this project's scope).
