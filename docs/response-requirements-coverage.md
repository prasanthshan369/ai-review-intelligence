# Review Response Intelligence Agent (Agent 4) — Requirements Coverage

Date: 2026-12-08. Source: assessment PDF section 4 (Agent 4).

> [!NOTE]
> **Verification status**
> - Offline unit/pipeline tests (`pytest -q`): `798 passed, 44 deselected` overall (`FakeStructuredLLM`, `FakeEmbedder`, Qdrant `:memory:`); `pytest -m db`: `31 passed` (re-run 2026-12-09). Backend checks `mypy core api` (`111` files) and `ruff check .` pass cleanly; frontend `web/` passes `lint`, `typecheck`, `build`, and `npm test` (`32` files, `168` tests).
> - DB + API integration tests (`20` `@pytest.mark.db` tests collected, incl. `test_api_response.py` & `test_db_responses.py`): passed on local PostgreSQL in prior steps (fake LLM + fake embeddings; not re-run in this docs pass).
> - Live Gemini: passed on 2 sample reviews in Step 11 AND on 7 reviews end to end on 2026-12-08 using `gemini-3.5-flash-lite` + `gemini-embedding-2` (`data/output/response_live_lite.xlsx`: `total=7, succeeded=7, failed=0, flagged=1, approval_required=2, low_uniqueness=0`; see [COMPLIANCE_AUDIT.md](implementation/COMPLIANCE_AUDIT.md)). Larger 12-review live batches, default `gemini-3.8-flash` (blocked by instant `429`), and Qdrant server mode remain `Not live-tested`.
> - GBP review import and GBP publishing: **Mock** only (no GBP API access).

Status labels: `Implemented`, `Mock`, `Partial`, `Pending`, `Not live-tested`.

## 1. Functional requirements (FR 1–15)

| PDF requirement | Status | Implementation | Proving test(s) |
|---|---|---|---|
| **FR1** Accept review data through Excel, API or GBP integration | Excel + API Implemented; GBP review import Mock (`core/gbp/`, `/response/gbp/import`) | `core/excel/reader.py:read_reviews_excel`, `scripts/run_response_excel.py`, `POST /review-intelligence/jobs[/excel]` then `POST /response/jobs` | `tests/unit/test_run_response_excel.py::test_fake_mode_end_to_end_with_invalid_row`, `tests/integration/test_api_response.py::test_full_workflow` |
| **FR2** Analyse the review context before generating | Implemented (reuses Agent 3 analysis) | `core/agents/response_generator/pipeline.py`, `nodes/context.py` | `tests/unit/test_response_pipeline.py::test_failed_agent3_row_becomes_failed_agent4_row_and_order_is_kept`, `tests/unit/test_response_context.py::test_agent3_fields_are_mapped` |
| **FR3** Positive, negative, neutral and mixed responses | Implemented | `prompts/reply_generation.py` (sentiment rule), `core/guardrails/outcome.py:decide_approval` | `tests/unit/test_reply_generation_prompt.py::test_sentiment_rule_matches_review`, `tests/unit/test_guardrail_outcome.py::test_negative_and_mixed_require_approval` |
| **FR4** Consider business name, brand, location and category | Implemented | `prompts/reply_generation.py:_business_section`; store-level history by GBP Location ID | `tests/unit/test_reply_generation_prompt.py::test_every_pdf_d_input_is_present`, `tests/unit/test_response_uniqueness.py::test_store_check_skipped_without_location` |
| **FR5** Understand actual feedback, respond contextually | Implemented | Agent 3 aspects/intent in the prompt; LLM judge rule 8 | `tests/unit/test_response_context.py::test_agent3_fields_are_mapped` |
| **FR6** Unique responses for similar reviews | Implemented | `uniqueness.py:UniquenessChecker`, batch memory, regeneration loop in `graph.py` | `tests/integration/test_response_pipeline_fake.py::test_pdf_section_a_reviews_and_bank_review_in_fake_mode`, `tests/unit/test_response_graph.py::test_too_similar_draft_is_regenerated_then_accepted` |
| **FR7** History at store and brand levels | Implemented | `vector_store.py:search_store_history`, `search_brand_history` (Qdrant) | `tests/unit/test_response_uniqueness.py::test_store_max_never_exceeds_brand_max_with_batch_matches` |
| **FR8** Avoid repeating previous responses | Implemented | Similarity threshold + previous replies quoted in the prompt | `tests/unit/test_response_uniqueness.py::test_exact_duplicate_in_brand_history_needs_regeneration`, `tests/unit/test_response_context.py::test_previous_responses_exclude_same_review_other_brands_and_rejected` |
| **FR9** Multiple and regional languages | Implemented (Tamil/Hindi rules; judge reads any language); live Tamil generation validated once, other languages Not live-tested | `language.py`, `rules.py` (Tamil/Hindi patterns, script check), judge always runs for non-English | `tests/unit/test_response_graph.py::test_non_english_reply_runs_judge_even_when_disabled`, `tests/unit/test_reply_script_check.py::test_tamil_reply_with_bengali_letters_is_flagged` |
| **FR10** Professional brand tone and guidelines | Implemented | `BrandVoice`, `brand_config.py` (JSON), `brand_voices` table + `PUT /response/brand-voices` | `tests/unit/test_response_pipeline.py::test_brand_voice_is_applied_to_generation_prompt`, `tests/unit/test_brand_config.py` |
| **FR11** Configurable templates and brand instructions | Implemented (templates are style guidance, never sent verbatim) | `BrandVoice.response_templates`, `communication_guidelines`, `avoid_phrases` | `tests/unit/test_reply_generation_prompt.py::test_templates_are_marked_style_only` |
| **FR12** Human approval before publishing, esp. negative/sensitive | Implemented | `decide_approval`; `approval.py`; `POST /response/responses/{id}/approve|reject`, `PATCH` edit | `tests/unit/test_response_approval.py`, `tests/integration/test_api_response.py::test_full_workflow` |
| **FR13** GBP reply integration where permitted | Mock | `core/publishing/mock_publisher.py:MockGBPPublisher` behind the `Publisher` protocol | `tests/unit/test_mock_publisher.py` |
| **FR14** Generation and publishing status | Implemented | `ResponseOutput` statuses, `responses` table, Excel columns | `tests/unit/test_response_approval.py::test_apply_publish_success_and_failure_then_retry`, `tests/integration/test_db_responses.py::test_workflow_updates_and_queue_filter` |
| **FR15** Bulk response generation | Implemented | `batch.py:run_response_batch` (one embed call, brand grouping, concurrency), `POST /response/jobs` | `tests/unit/test_response_runner.py::test_same_brand_runs_sequentially_and_brands_run_concurrently` |

## 2. Input and output Excel

| PDF item | Status | Implementation | Test |
|---|---|---|---|
| Input: Review ID, GBP Location ID, Business Name, Brand Name, Business Category, Review Text, Star Rating, Reviewer Name (optional), Review Date | Implemented | `read_reviews_excel` (shared with Agent 3); sample `data/samples/response_sample_input.xlsx` | `tests/unit/test_run_response_excel.py::test_sample_workbook_has_pdf_input_columns` |
| Output: the 11 columns in PDF order | Implemented | `RESPONSE_OUTPUT_COLUMNS`, `core/excel/response_writer.py` | `tests/unit/test_response_excel_writer.py::test_columns_match_pdf_exactly_and_sheet_names` |
| Extra `Review Notes` sheet (not a PDF column set) | Implemented | `NOTES_COLUMNS` | `tests/unit/test_response_excel_writer.py::test_flagged_row_and_notes` |
| **Extra feature (not PDF)**: Standalone Agent 4 Excel upload (Case A: v2 Agent 3 export reuse; Case B: raw reviews -> Agent 3 -> Agent 4) + `/response/template` | Implemented (DB tests `@pytest.mark.db` require PostgreSQL) | `core/excel/workbook_detection.py`, `core/excel/agent3_export_reader.py`, `api/services/response_uploads.py`, `POST /response/uploads`, `POST /response/uploads/{id}/start`, `GET /response/uploads/{id}`, `UnifiedUploadCard.tsx` | `tests/unit/test_workbook_detection.py`, `tests/unit/test_agent3_export_reader.py`, `tests/unit/test_response_uploads_service.py`, `tests/integration/test_response_upload_api.py`, `UploadForm.test.tsx` |

## 3. Section A — uniqueness example (Good / Excellent / Good Staff / Nice Service / Very Good Experience)

Implemented. Fake mode: 5 different replies (`test_pdf_section_a_reviews_and_bank_review_in_fake_mode`, CLI sample run). Live: 2 of the 5 run once; the second reply was 0.89 similar to the first after 3 attempts and was routed to approval as low uniqueness (see Step 11 doc). Full 5-review live run: `Not live-tested`.

## 4. Section B — uniqueness engine (B.1–B.10)

| PDF requirement | Status | Implementation | Test |
|---|---|---|---|
| B.1 History of generated and published responses | Implemented | Qdrant `responses` collection (Pending/Approved count, Rejected excluded); PostgreSQL `responses` | `test_response_vector_store.py::test_set_approval_status_updates_payload_and_history` |
| B.2 Check same store | Implemented | `search_store_history` | `test_response_uniqueness.py::test_store_check_skipped_without_location` |
| B.3 Check other stores of the brand | Implemented | `search_brand_history` | `test_response_uniqueness.py::test_other_brands_identical_reply_is_ignored` |
| B.4 Embedding similarity | Implemented (Gemini embeddings live-tested once; `FakeEmbedder` is Mock) | `GeminiEmbedder`, cosine in Qdrant | `test_response_embedder_live.py` (live, passed earlier) |
| B.5 Regenerate above threshold | Implemented | `graph.py` evaluate → generate loop | `test_response_graph.py::test_still_similar_after_max_attempts_keeps_best_and_needs_approval` |
| B.6 Vary structure/vocabulary/style | Implemented (prompt + regeneration feedback) | `feedback.py`, `build_regeneration_feedback` | `test_response_uniqueness.py::test_feedback_names_similar_reply_and_generic_phrase` |
| B.7 Avoid generic phrases | Implemented | `DEFAULT_GENERIC_PHRASES`, brand `avoid_phrases` | `test_response_uniqueness.py::test_generic_phrase_alone_triggers_regeneration` |
| B.8 Stay natural and relevant | Implemented (prompt rule; judge rule 8) | `prompts/reply_generation.py` | `test_reply_generation_prompt.py::test_system_instruction_has_pdf_role_and_ten_instructions` |
| B.9 Brand tone and vocabulary | Implemented | `BrandVoice.tone`, `preferred_vocabulary` | `test_response_pipeline.py::test_brand_voice_is_applied_to_generation_prompt` |
| B.10 Configurable threshold | Implemented | `RESPONSE_SIMILARITY_THRESHOLD`, per-brand `similarity_threshold` | `test_response_uniqueness.py::test_brand_voice_threshold_override_beats_default` |

## 5. Section C — guardrails

| Scenario / rule | Status | Implementation | Test |
|---|---|---|---|
| Positive / negative / mixed handling | Implemented | Prompt sentiment rule; judge rule 8 | `test_reply_generation_prompt.py::test_sentiment_rule_matches_review` |
| Angry customer: empathetic, no arguing | Implemented | `Argumentative` reply rule + judge | `test_guardrail_rules.py::test_reply_categories_are_detected` |
| Refund request: no unauthorized promise | Implemented | `REFUND_PROMISE_PATTERNS` (English/Tamil/Hindi), refund hint in prompt | `test_response_graph.py::test_refund_promise_is_regenerated_and_judge_skipped_on_bad_draft` |
| Legal complaint: manual approval | Implemented | review rules → Flagged + approval | `test_guardrail_rules.py::test_bank_example_review_and_bad_reply_are_flagged` |
| Medical/financial: human review | Implemented | review rules | `test_guardrail_rules.py::test_review_categories_are_detected` |
| Abusive language: stay professional | Implemented | review + reply profanity rules | `test_guardrail_rules.py::test_review_categories_are_detected` |
| Personal information never exposed | Implemented | PII rule on reply (phone/email/IDs) | `test_guardrail_rules.py::test_reply_pii_copied_from_review_is_called_out` |
| Fake/unsupported claims, commitments | Implemented | `COMMITMENT_PATTERNS`, judge rule 2 | `test_guardrail_rules.py::test_non_english_commitments_are_detected` |
| Misleading promotion, internal process | Implemented | `PROMOTION_TERMS`, `INTERNAL_PROCESS_TERMS` | `test_guardrail_rules.py::test_reply_categories_are_detected` |
| Flag sensitive complaints for approval | Implemented | `evaluate_guardrails` + `decide_approval` | `test_guardrail_outcome.py::test_flagged_requires_approval_even_for_positive` |
| Human edits re-checked | Implemented | `approval.py:apply_edit` | `test_response_approval.py::test_edit_rechecks_guardrails_and_replaces_point` |

## 6. Section D — prompt architecture

Implemented: every INPUT field, the role, the 10 instructions and the OUTPUT fields (`GeneratedReply` + computed Uniqueness Score and Guardrail Status). `tests/unit/test_reply_generation_prompt.py::test_every_pdf_d_input_is_present`, `test_system_instruction_has_pdf_role_and_ten_instructions`.

## 7. Known gaps

- GBP review import (`MockGBPReviewSource`, `/response/gbp/locations`, `/response/gbp/import`) and GBP reply publishing (`MockGBPPublisher`) are **Mock** only; real Google Business Profile OAuth/API adapters are **Pending** (no GBP API access).
- Approval UI: Implemented in `web/src/features/approvals/` (see `docs/implementation/agent4/FRONTEND_*.md` and [frontend-08-approvals-ui.md](explanations/frontend-08-approvals-ui.md)); Brand Voice UI editing is not exposed in `/brands` (managed via `PUT /response/brand-voices` or CLI JSON).
- No user accounts / RBAC: who approved is not recorded (`reviewed_at` is persisted).
- Live coverage is 7 reviews on `gemini-3.5-flash-lite` ([COMPLIANCE_AUDIT.md](implementation/COMPLIANCE_AUDIT.md)); default `gemini-3.8-flash` and Qdrant server mode (`RESPONSE_QDRANT_URL`) are `Not live-tested`. Threshold `0.85` may sit tight for short positive replies under `gemini-embedding-2` and can be overridden per brand via `BrandVoice.similarity_threshold`.
