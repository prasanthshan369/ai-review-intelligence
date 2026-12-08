# Agent 4 — Step 6: Reply Generation

**Status:**
- Generation prompt, `generate_reply` node, combined feedback, judge fix: **Implemented** (unit-tested); later wired into Step 7.
- Live generation: passed once on `gemini-3.5-flash-lite` (2 calls). The default `gemini-3.8-flash` is `Not live-tested`.
- Fake generation: **Mock** (`LLM_MODE=fake`).
- *(Historical Step 6 snapshot below.)*

The concepts (prompt sections vs PDF §D, the "Good Staff" regeneration example, feedback vs random templates, the judge fix) are explained in [docs/explanations/20-response-generation.md](../../explanations/20-response-generation.md). This file covers how the step is implemented.

## 1. Purpose and responsibilities
Turn a `ResponseContext` (Step 5) into a validated `GeneratedReply` with one LLM call. On a retry, include the previous draft and precise feedback from uniqueness (Step 3) and guardrails (Step 4).

The step also fixes the judge so it no longer flags review-only categories, and adds deterministic fake generation.

## 2. Architecture and folders
```
core/agents/response_generator/
  prompts/reply_generation.py   SYSTEM_INSTRUCTION, build_generation_prompt (text only)
  prompts/tags.py               escape_tags (shared by both prompts; was private in the judge prompt)
  prompts/guardrail_judge.py    "review is background only"; review-only categories not allowed
  nodes/generate_reply.py       generate_reply (one LLM call)
  nodes/guardrail_judge.py      drops review-only findings
  feedback.py                   build_combined_feedback (pure)
core/guardrails/outcome.py      REVIEW_ONLY_CATEGORIES made public (was _REVIEW_ONLY_CATEGORIES)
core/llm/fake_client.py         GeneratedReply mock
```

## 3. Important classes and functions
| Name | Kind | Role |
|---|---|---|
| `SYSTEM_INSTRUCTION` | constant | PDF §D role and 10 instructions, plus the untrusted-tag rule |
| `build_generation_prompt(context, *, previous_draft=None, feedback=None)` | pure | The labelled sections. REGENERATION is added only for a retry. `previous_draft` and `feedback` must be given together (`ValueError`). |
| `generate_reply(llm, context, *, previous_draft, feedback, temperature)` | async LLM | `GeneratedReply`. Language is lowercased and stripped. A same-draft retry raises `LLMResponseError`. `LLMError` propagates. The model's approval flag is kept. |
| `build_combined_feedback(uniqueness_check, fixable_findings)` | pure | Guardrail feedback first, then uniqueness feedback. None when there is nothing to fix. |
| `run_guardrail_judge` | async LLM | Now drops Legal, Medical and Financial findings. `passed` is recomputed. |

## 4. Input → Processing → Output
- **Input:** `ResponseContext`, `StructuredLLM`, temperature (`RESPONSE_GENERATION_TEMPERATURE`, 0.7), and optionally the previous draft and feedback
- **Processing:**
  1. Build the prompt: BUSINESS, REVIEW, ANALYSIS, BRAND, AVOID, PREVIOUS/APPROVED, LANGUAGE, RULES, OUTPUT, [REGENERATION].
  2. Make one `generate_structured(..., GeneratedReply, system_instruction=SYSTEM_INSTRUCTION)` call.
  3. Reject a same-draft retry (`normalize_for_match`) and normalize the language.
  4. Log only the review ID, language, relevance, approval flag and character count.
- **Output:** `GeneratedReply` (generated_response, response_language, contextual_relevance, approval_required, manual_review_reason)

## 5. Example
"Good Staff" (R201, 5★, Positive):
- **Attempt 1:** a reply that is 0.91 similar to history.
- **Feedback:** `build_combined_feedback` returns "Your draft is too similar (similarity 0.91, limit 0.85) to this earlier reply: "…". Rewrite it with a different opening…".
- **Attempt 2:** `generate_reply(..., previous_draft, feedback)` produces a new reply. If the model returns the same text again, the node raises `LLMResponseError("regeneration returned the same draft")`.

## 6. Design decisions
- **Only the first name** of the reviewer is put in the prompt; the review date and surname never are. This is PII minimisation, and the PDF §C says "never expose confidential information".
- **Conditional rules:** the refund rule appears only when `refund_requested`, and the sensitive-review rule only when there are `review_findings`. This keeps the prompt focused.
- **Uniqueness Score and Guardrail Status** (PDF §D outputs) are computed by code, not asked from the model.
- **Review-only categories are filtered in the node as well as in the prompt.** The prompt reduces them; the filter guarantees it.
- **`escape_tags`** moved to `prompts/tags.py` because two prompts now use it.

## 7. Configuration and dependencies
`RESPONSE_GENERATION_TEMPERATURE` (0.7, Step 1) is passed in by the caller. No new settings or dependencies.

## 8. Test results (actual)
| File | Result |
|---|---|
| `tests/unit/test_reply_generation_prompt.py` | **17 passed**. Covers:<br>• every PDF §D input<br>• the system role and 10 instructions<br>• templates marked style-only<br>• the AVOID list (defaults and brand)<br>• history labels, and empty history shown as "None"<br>• target language vs "same language and script"<br>• the 4 sentiment rules<br>• the refund rule only when requested<br>• the sensitive-review rule<br>• tag escaping<br>• REGENERATION only with feedback<br>• draft and feedback required together<br>• first name only, with no surname or date |
| `tests/unit/test_generate_reply_node.py` | **7 passed**. Covers:<br>• validated reply, system instruction and temperature<br>• language normalised<br>• the model's approval flag kept<br>• regeneration prompt<br>• same draft gives `LLMResponseError`<br>• `LLMError` propagates<br>• fake LLM regeneration gives a new reply |
| `tests/unit/test_response_feedback.py` | **5 passed**: uniqueness only, guardrail only (with and without a check), both with the guardrail first, none gives None |
| `tests/unit/test_fake_llm.py` | 2 new: deterministic and prompt-specific mock reply; skips text already in the prompt |
| `tests/unit/test_guardrail_judge_node.py` | Prompt test replaced (the Step 6 spec changed the allowed list); 2 new: review-only findings dropped (verdict becomes passed), reply findings survive |
| `tests/integration/test_reply_generation_live.py` | `@pytest.mark.live`, 2 calls, **2 passed** (run once, `gemini-3.5-flash-lite`) |

- `pytest -q`: **514 passed, 21 deselected**
- `mypy core`: no issues in 62 source files
- `ruff check .`: all checks passed

## 9. Known limitations and pending items
- **Live Tamil reply:** correct language (`ta`), but it contained one Bengali-script word and the commitment "we will take immediate action to improve". **Fixed after Step 6:**
  - Tamil/Hindi promise patterns in `rules.py`
  - `check_reply_script`, which gives the new `Unexpected Script` category (fixable, so the reply is regenerated)
  - a single-script rule in the LANGUAGE prompt section
  - a multilingual instruction in the judge prompt

  Step 7 must call `check_reply(..., reply_language=reply.response_language)`. See [STEP_04_GUARDRAILS.md §12](STEP_04_GUARDRAILS.md#12-step-6-fix-tamilhindi-promises-and-mixed-scripts).
- **Live validation of the fix:** run once on `gemini-3.5-flash-lite`, exactly 4 API calls (2 judge, 2 generation), retries off, **4 passed**. The new Tamil reply was `ta` with Tamil script only, but it ended with the soft commitment "உங்கள் அனுபவத்தை மேம்படுத்த உரிய கவனம் செலுத்துவோம்" ("we will pay due attention to improving your experience"). A soft-commitment rule now flags it. That rule is unit-tested, not live-tested.
- `contextual_relevance` is the model's own self-assessment (1.0 in both live runs), not a measured score.
- The fake generator is English only and not semantic.
- The judge's review-only filter was exercised live: the safe Tamil apology passed with no Legal/Medical/Financial finding. The default `gemini-3.8-flash` is still `Not live-tested`.
- Not done yet: the attempt loop, uniqueness/guardrail wiring, combining the model's approval flag with `decide_approval`, and batch embedding (Step 7).

## 10. Next step
**Step 7 — LangGraph + bulk runner:**
- context, generate, uniqueness check and guardrails, then regenerate up to `RESPONSE_MAX_ATTEMPTS`
- `pick_best`, approval decision, then `remember`
- batch embedding of review vectors
- same-brand sequential processing (`BatchMemory` is not concurrency-safe)
