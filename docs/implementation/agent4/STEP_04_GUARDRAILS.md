# Agent 4 — Step 4: Guardrails

**Status:**
- Rules, outcome and approval decision: **Implemented** (unit-tested).
- LLM judge: **Implemented**, **Not live-tested**.
- Wiring into the generate/regenerate loop: **Pending** (Steps 6–7).

The concepts (the two checks, the bank example, regex vs judge, the PDF section C approval table) are explained in [docs/explanations/18-response-guardrails.md](../../explanations/18-response-guardrails.md). This file covers how the step is implemented.

## 1. Purpose and responsibilities
Prevent inappropriate or misleading replies (PDF Agent 4 §C) and decide whether a reply needs human approval (FR 12). The step:
- detects sensitive reviews
- detects unsafe replies (rules plus an optional LLM judge)
- merges the findings into a `GuardrailOutcome`
- produces regeneration feedback
- decides `ApprovalDecision`

It also includes a small Step 3 fix: the same review no longer counts as its own history.

## 2. Architecture and folders
```
core/guardrails/
  rules.py            check_review, check_reply, has_refund_request (pure, no LLM)
  outcome.py          evaluate_guardrails, build_guardrail_feedback, decide_approval (pure)
core/agents/response_generator/
  prompts/guardrail_judge.py   GUARDRAIL_JUDGE_SYSTEM_PROMPT, build_guardrail_judge_prompt
  nodes/guardrail_judge.py     run_guardrail_judge (the only LLM call in this step)
  vector_store.py, uniqueness.py   exclude_review_id / review_id (Step 3 fix)
core/schemas/response.py       GuardrailOutcome, ApprovalDecision (new)
```

## 3. Important classes and functions
| Name | Kind | Role |
|---|---|---|
| `check_review(review, analysis)` | pure | Legal / medical / financial complaints (only when Agent 3 says the review is not Positive, or Agent 3 failed), Agent 3 complaint-category and intent signals, abusive language, PII |
| `check_reply(reply_text, *, review_text)` | pure | Refund or compensation promise, unauthorized commitment, PII (notes when copied from the review), internal process, misleading promotion, arguing, abusive language |
| `has_refund_request(review_text)` | pure | Hint for the Step 6 prompt; not a finding |
| `run_guardrail_judge(llm, *, review, reply_text, brand_voice)` | async LLM | Returns `LLMJudgeResult`; forces `source="llm"`; temperature 0.0; `LLMError` propagates |
| `evaluate_guardrails(review_findings, reply_findings, judge_result, *, judge_error)` | pure | Merge, deduplicate by (source, category), Flagged/Passed, reasons, fixable findings, judge fail-safe |
| `build_guardrail_feedback(fixable_findings)` | pure | One instruction per category, for the regenerate prompt |
| `decide_approval(*, sentiment, guardrail_outcome, low_uniqueness, brand_voice, default_auto_approve)` | pure | `ApprovalDecision(approval_required, auto_approved, reasons)` |
| `GuardrailOutcome` / `ApprovalDecision` | schemas | Validators: Flagged ⇔ findings; Flagged ⇒ approval required; approval required ⇒ reasons; fixable ⊆ findings; never both required and auto-approved |

## 4. Rule lists
Module constants in `rules.py`, each with a comment naming the PDF row it covers: `LEGAL_TERMS` (including நீதிமன்றம், வழக்கு, अदालत, वकील), `MEDICAL_TERMS`, `FINANCIAL_TERMS`, `PROFANITY_TERMS`, `REFUND_REQUEST_TERMS`, `REFUND_PROMISE_PATTERNS`, `COMMITMENT_PATTERNS`, `PII_PATTERNS` (email, Aadhaar 4-4-4, PAN, +91 phone, 12–19 digit numbers), `INTERNAL_PROCESS_TERMS`, `PROMOTION_TERMS` and `ARGUMENT_TERMS`.

All matching runs on `normalize_for_match` text, reused from Agent 3's evidence validator. English terms use word boundaries. Tamil/Hindi terms don't, because their combining vowel signs are not regex word characters.

## 5. Input → Processing → Output
- **Input:** `ReviewInput`, `Agent3Output`, draft reply text, `BrandVoice`, and optionally an LLM
- **Processing:**
  1. `check_review`
  2. `check_reply`
  3. optionally `run_guardrail_judge`; on `LLMError`, record `judge_error=type(exc).__name__`
  4. `evaluate_guardrails`
  5. if `fixable_findings` is not empty, `build_guardrail_feedback` and regenerate (Step 6)
  6. `decide_approval`, which also takes Agent 3 sentiment and Step 3 low uniqueness
- **Output:** `GuardrailOutcome` and `ApprovalDecision`. These feed `ResponseOutput.guardrail_status`, `guardrail_findings`, `approval_required` and `manual_review_reasons` (Steps 6–7).

## 6. Example
ABC Bank review: *"You charged me twice. Refund now or I'm going to consumer court!"* (Negative).
- `check_review` gives [Legal Complaint: "review mentions 'consumer court'", Financial Complaint: "review mentions 'charged me twice'"].
- Draft "Sorry! We will refund you within 24 hours." gets `check_reply` findings [Refund or Compensation Promise, Unauthorized Commitment]. Both are fixable, so the feedback is "Remove the refund or compensation promise; …; do not commit to fixes, guarantees or timelines."
- The regenerated draft passes `check_reply`. The outcome is still Flagged (from the review side), so `decide_approval` returns `approval_required=True` with reasons ["Negative review requires human approval", "Legal Complaint: …", "Financial Complaint: …"].

## 7. Step 3 fix (same review is not its own history)
- `search_brand_history` and `search_store_history` take `exclude_review_id` (a Qdrant `must_not` on `review_id`; `review_id` is also a server-mode payload index).
- `BatchMemory.add` stores `review_id`, and `max_similarity(exclude_review_id=...)` skips entries with it.
- `UniquenessChecker.check(review_id=...)` passes it through. `remember()` records `stored.review_id`.

## 8. Configuration and dependencies
| Setting | Default | Use |
|---|---|---|
| `RESPONSE_LLM_JUDGE_ENABLED` | true | Step 7 calls the judge only when enabled |
| `RESPONSE_AUTO_APPROVE_POSITIVE` | false | `decide_approval` default; `BrandVoice.auto_approve_positive` overrides it |

No new dependencies and no new settings.

## 9. Test results (actual)
| File | Result |
|---|---|
| `tests/unit/test_guardrail_rules.py` | **58 passed**: every category, a false-positive guard per category, the bank example, Tamil/Hindi legal terms, a Hindi refund request, Agent 3 signals, PII in review vs reply |
| `tests/unit/test_guardrail_judge_node.py` | **5 passed**: pass-through, `source` forced to "llm", `LLMError` propagates, prompt escaping, every category listed in the prompt |
| `tests/unit/test_guardrail_outcome.py` | **23 passed**: Passed vs Flagged, dedupe, judge error, fixable vs non-fixable, feedback text, every `decide_approval` branch including brand override |
| `tests/unit/test_response_uniqueness.py` | **31 passed** (2 new: re-run excluded in Qdrant and in batch) |
| `tests/unit/test_response_vector_store.py` | **27 passed** (1 new: `exclude_review_id`) |

- `pytest -q`: **453 passed, 17 deselected**
- `mypy core`: no issues in 56 source files
- `ruff check .`: all checks passed
- No live test was added and none was run in this step.

## 10. Known limitations and pending items
- Regex is English-first with a few Tamil/Hindi terms. Other languages and paraphrases depend on the LLM judge.
- Keyword rules can over-flag. For example, "court" in a negative food-court review is flagged as a legal complaint. This errs toward human review, which is the safe direction.
- "We'll make sure …" is treated as an unauthorized commitment, as specified, even in friendly replies. That can cost an extra regeneration.
- The judge prompt has not been run against real Gemini. `FakeStructuredLLM` (`LLM_MODE=fake`) does not support `LLMJudgeResult` yet, so the Step 7 fake mode will need it. *(Both addressed in Step 5: fake judge support added; live test passed once on `gemini-3.5-flash-lite`. See [STEP_05_CONTEXT.md](STEP_05_CONTEXT.md).)*
- Not done yet: the reply generation prompt and node (Step 6), graph wiring and the attempt loop (Step 7), and persisting outcomes (Step 9).

## 11. Next step
**Step 5 — Context node:** build the generation context from Agent 3 output (M6: a Failed Agent 3 row fails the Agent 4 row), `has_refund_request`, `check_review` findings and approved examples.
