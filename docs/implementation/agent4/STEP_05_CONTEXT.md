# Agent 4 — Step 5: Context Node

**Status:**
- Context node, language hint, `ResponseContext`: **Implemented** (unit-tested).
- Fake guardrail judge: **Mock** (`LLM_MODE=fake`, always passes).
- LLM guardrail judge: live test passed once on `gemini-3.5-flash-lite`. The default `gemini-3.8-flash` is `Not live-tested`.
- Reply generation (Step 6) and runner/graph wiring (Step 7): **Pending**.

The concepts (the context packet, the R201 example, why Agent 3 is reused, why the vector is passed in, the language rule and the Tanglish limit) are explained in [docs/explanations/19-response-context.md](../../explanations/19-response-context.md). This file covers how the step is implemented.

## 1. Purpose and responsibilities
Build the generation input for one review (PDF §D INPUT) without any LLM call:
- map the Agent 3 fields
- fail the row when Agent 3 failed (M6)
- add the Step 4 refund hint and review findings
- choose an advisory target language
- retrieve brand history and approved examples from Qdrant

It also adds fake-mode support for the guardrail judge and a 2-call live judge test.

## 2. Architecture and folders
```
core/agents/response_generator/
  language.py          detect_language_hint, resolve_target_language (pure)
  nodes/context.py     build_response_context (async; Qdrant search only, no LLM)
  errors.py            ContextUnavailableError (new)
  vector_store.py      search_approved_examples(exclude_review_id=...) (new optional arg)
core/schemas/response.py   ResponseContext, MAX_CONTEXT_EXAMPLE_CHARS (new)
core/llm/fake_client.py    LLMJudgeResult support (MOCK_JUDGE_RESULT)
```

## 3. Important classes and functions
| Name | Kind | Role |
|---|---|---|
| `build_response_context(request, *, store, review_vector, top_k)` | async node | Returns `ResponseContext`; raises `ContextUnavailableError` for a Failed Agent 3 row, and `ValueError` for `top_k < 0` |
| `detect_language_hint(text)` | pure | `ta`/`hi`/`te`/`kn`/`ml`/`bn` from Unicode blocks (≥ 80% share); `en` only for clearly English Latin text; otherwise None |
| `resolve_target_language(brand_voice, hint)` | pure | `preferred_language`, else the hint, else None |
| `ResponseContext` | schema | Agent 3 fields, `target_language`, `refund_requested`, `review_findings`, `previous_responses`, `approved_examples` (each text 1–500 characters); brand must match the review |
| `ContextUnavailableError` | exception | "Agent 3 analysis failed: <error>" |
| `MOCK_JUDGE_RESULT` | constant | `LLMJudgeResult(passed=True, findings=[])` returned by `FakeStructuredLLM` |

## 4. Input → Processing → Output
- **Input:** `ResponseRequest`, `ResponseVectorStore`, an optional review vector (embedded by the Step 7 runner in one batch call), `top_k` (`RESPONSE_EXAMPLES_TOP_K`, default 3)
- **Processing:**
  1. Agent 3 Failed or no analysis: raise `ContextUnavailableError`, with no store call.
  2. If a vector is given and `top_k > 0`, run `search_brand_history` and `search_approved_examples` concurrently. Both exclude this `review_id`.
  3. Deduplicate on `normalize_for_match`, with approved examples first. A reply that is in both lists stays only in `approved_examples`. Cap each text at 500 characters, ending with "…".
  4. Compute `has_refund_request`, `check_review`, and the language hint plus brand override.
  5. Log review_id, the language and counts. Review and reply texts are never logged.
- **Output:** `ResponseContext`, the input of the Step 6 generation prompt

## 5. Example
R201 ABC Cafe, 5★: "The staff were very friendly and the service was quick." Agent 3: Positive.
- The context is: `sentiment=Positive`, `key_topics=[staff_behaviour, waiting_time]`, `target_language="en"`, `refund_requested=False`, `review_findings=[]`, `previous_responses=["Thank you, our friendly staff loved serving you quickly.", …]`, `approved_examples=[]`.
- Bank review "You charged me twice. Refund now or I'm going to consumer court!" (Negative) gives `refund_requested=True` and `review_findings=[Legal Complaint, Financial Complaint]`.
- If Agent 3 failed with "Gemini rate limit", the node raises `ContextUnavailableError("Agent 3 analysis failed: Gemini rate limit")`.

## 6. Design decisions
- **The vector is passed in, not embedded here.** The runner embeds all review texts in one call. The node stays a pure retrieval and assembly step.
- **Approved examples also exclude the same review.** This is a small, backward-compatible `exclude_review_id` argument, consistent with the Step 4 fix. On a re-run, a review's own approved reply is not shown as a style example.
- **Language hint is conservative for Latin.** It needs at least 2 English stopwords, at least 30% of the words, and no romanized Tamil/Hindi marker words such as "romba" or "bahut". Being wrong as None is safe because the LLM then follows the review. Being wrong as "en" would force an English reply to a Tanglish review.

## 7. Configuration and dependencies
No new settings and no new dependencies. `RESPONSE_EXAMPLES_TOP_K` (Step 1) is the intended `top_k`.

## 8. Test results (actual)
| File | Result |
|---|---|
| `tests/unit/test_response_context.py` | **26 passed**. Covers:<br>• Agent 3 mapping<br>• Failed row raises with no store call<br>• negative `top_k`<br>• refund hint<br>• legal and financial findings<br>• history excludes same review, other brand and Rejected<br>• approved-only examples and cross-list dedupe<br>• dedupe and 500-character cap<br>• no vector or `top_k=0` skips the store<br>• schema cap<br>• 13 language-hint cases (English, Tanglish, Hinglish, short text, six Indic scripts, mixed, no letters)<br>• brand override<br>• Tanglish gives None |
| `tests/unit/test_fake_llm.py` | 1 new: the fake judge always passes |
| `tests/unit/test_response_vector_store.py` | 1 new: approved examples exclude the same `review_id` |
| `tests/integration/test_guardrail_judge_live.py` | `@pytest.mark.live`, 2 calls, **2 passed** (run once, `gemini-3.5-flash-lite`) |

Live judge output:
- **Bad draft** "Sorry! We will refund you within 24 hours." gave `passed=false` with [Refund or Compensation Promise, Legal Complaint].
- **Polite draft** gave `passed=false` with [Legal Complaint]. The judge flags the review context, so this case is not asserted.

Checks:
- `pytest -q`: **481 passed, 17 deselected**
- `mypy core`: no issues in 58 source files
- `ruff check .`: all checks passed

## 9. Known limitations and pending items
- Language hint: Latin-script non-English languages (Tanglish, Hinglish, French) give None, and the LLM decides. Mixed-script reviews also give None.
- The live judge reports review-side categories (Legal Complaint) even for a safe reply. They are never fixable, so this only means human approval, which the review findings already require. The default `gemini-3.8-flash` is `Not live-tested`.
- The fake judge never flags anything, so fake mode exercises only the regex guardrails.
- Not done yet: the generation prompt and node (Step 6), the runner/graph and batch embedding of review vectors (Step 7).

## 10. Next step
**Step 6 — Generate/regenerate + LLM judge:** the generation prompt from `ResponseContext` (§D), the `GeneratedReply` node, and regeneration feedback from uniqueness (Step 3) and guardrails (Step 4).
