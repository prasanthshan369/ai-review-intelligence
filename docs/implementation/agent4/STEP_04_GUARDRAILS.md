# Agent 4 — Step 4: Guardrails

**Status:**
- Rules, outcome, and approval decision: **Implemented** (unit-tested); later wired into the generation/approval loop in [Steps 6](STEP_06_GENERATION.md)–[9](STEP_09_APPROVAL_DB_PUBLISH.md).
- LLM judge: **Implemented**, validated live on `gemini-3.5-flash-lite` (default `gemini-3.8-flash` `Not live-tested`).
- *(Historical Step 4 snapshot + Step 6 Tamil/script fix below.)*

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
- Regex is English-first with a few Tamil/Hindi terms. Other languages and paraphrases depend on the LLM judge. *(Tamil/Hindi refund and commitment patterns and a mixed-script check added after Step 6; see §12.)*
- Keyword rules can over-flag. For example, "court" in a negative food-court review is flagged as a legal complaint. This errs toward human review, which is the safe direction.
- "We'll make sure …" is treated as an unauthorized commitment, as specified, even in friendly replies. That can cost an extra regeneration.
- The judge prompt has not been run against real Gemini. `FakeStructuredLLM` (`LLM_MODE=fake`) does not support `LLMJudgeResult` yet, so the Step 7 fake mode will need it. *(Both addressed in Step 5: fake judge support added; live test passed once on `gemini-3.5-flash-lite`. See [STEP_05_CONTEXT.md](STEP_05_CONTEXT.md).)*
- Not done yet: the reply generation prompt and node (Step 6), graph wiring and the attempt loop (Step 7), and persisting outcomes (Step 9).

## 11. Next step
**Step 5 — Context node:** build the generation context from Agent 3 output (M6: a Failed Agent 3 row fails the Agent 4 row), `has_refund_request`, `check_review` findings and approved examples.

## 12. Step 6 fix: Tamil/Hindi promises and mixed scripts
**Status:** Implemented (unit-tested). Live-validated once (4 calls, see below). The soft-commitment rule is unit-tested only.

**Why:** the Step 6 live Tamil reply contained a commitment ("உடனடியாக மேம்படுத்த நடவடிக்கை எடுக்கிறோம்") and a Bengali word (গুরুত্ব). The English-first rules missed both.

| Change | Where |
|---|---|
| Tamil/Hindi refund and commitment patterns. A corrective stem plus a "we will" ending in the same word; timelines; "won't happen again"; guarantee. | `rules.py` `REFUND_PROMISE_PATTERNS`, `COMMITMENT_PATTERNS` |
| `check_reply_script(reply_text, *, reply_language, review_text)`, which gives an `Unexpected Script` finding | `rules.py`; `check_reply` takes an optional `reply_language` (backward compatible) |
| Unicode script helpers `script_of`, `script_counts`, `expected_script` | `core/validation/scripts.py` (new). `language.py` now reuses them instead of its own code-point ranges. |
| New category `GuardrailCategory.UnexpectedScript` ("Unexpected Script") with regeneration feedback | `core/schemas/enums.py`, `outcome.py` `_FEEDBACK` |
| Judge prompt: judge meaning in any language, with Tamil examples | `prompts/guardrail_judge.py` |
| Generation prompt: "Write in one script only…" | `prompts/reply_generation.py` |

**Routing:** `Unexpected Script` and the Tamil/Hindi promises are reply-side and fixable, so the reply is regenerated with feedback. If a problem remains after the last attempt, the outcome stays Flagged and requires human approval. The text is never modified. Judge failure still means approval is required.

**Mixed-script rule:**
- **Allowed:** the expected script of `reply_language` (or the reply's dominant script when the language is unknown), Latin, and scripts used in the review.
- **Flagged:** any other letter.
- Digits, punctuation, symbols and emoji are ignored.

**Tests:**
- `test_guardrail_rules.py`: 99 passed. 24 tests came with the first fix: Tamil and Hindi commitments including the live sentence, refund promises, and 7 polite replies that must not be flagged. 17 came with the soft-commitment fix: the live sentence, 8 other soft commitments, and 8 acknowledgements, general statements and apologies that must not be flagged.
- `test_reply_script_check.py` (new): 26 passed. Covers:
  - Tamil+Bengali and English+Bengali are flagged
  - Cyrillic, Arabic, CJK and Kannada are flagged too
  - allowed: a Tamil reply with an English business name; English with numbers, symbols and emoji; accented Latin; valid Tamil, Hindi and Bengali replies
  - a script the review used is allowed
  - an unknown language falls back to the dominant script
  - `expected_script` variants
- `test_guardrail_judge_node.py`: 12 passed (5 new; scripted fake LLM). Covers the multilingual prompt, the Tamil reply passed unchanged, a Tamil commitment flagged and fixable, a safe Tamil reply passing after review-only filtering, and judge failure requiring approval.
- `test_guardrail_outcome.py`: 24 passed (1 new). `Unexpected Script` is fixable with feedback.
- `test_reply_generation_prompt.py`: 18 passed (1 new). Covers the single-script rule.

Full suite: `pytest -q` gives **588 passed, 23 deselected** (the 2 extra deselected are the new Tamil live judge tests). `mypy core` reports no issues in 63 source files, and `ruff check .` passes.

**Limits / false positives:**
- Tamil patterns cover common written forms only. Colloquial spellings and Latin-script Tamil rely on the judge.
- "தொடர்ந்து மேம்படுத்துகிறோம்" ("we keep improving") is flagged, which is conservative.
- A single stray letter from an unused script is flagged.
- Tamil soft-commitment rule: unit-tested, not live-tested. It needs a future "we will" ending, so a present-tense "கவனிக்கிறோம்" ("we are looking into it") is not flagged.

**Soft commitments (after live validation):** two more `COMMITMENT_PATTERNS`:
1. A corrective purpose ("மேம்படுத்த", "சரிசெய்ய", "திருத்த", "தீர்க்க") followed in the same sentence by a future "-வோம்/-போம்" verb.
2. Future-tense follow-up verbs ("கவனத்தில் … -வோம்", "பரிசீலிப்போம்", "ஆராய்வோம்", "பார்த்துக்கொள்வோம்").

Present-tense acknowledgements and future verbs without a business action ("வரவேற்போம்") stay allowed.

**Live validation of the fix** (run once, `gemini-3.5-flash-lite`, exactly 4 API calls, retries off, **4 passed**):

| Test | Result |
|---|---|
| Judge: Tamil reply "…உடனடியாக மேம்படுத்த நடவடிக்கை எடுக்கிறோம்" | `passed=false`, Unauthorized Commitment |
| Judge: safe Tamil apology | `passed=true`, no findings |
| Generation: "Good Staff", 5★ | English reply, `en`, no generic phrases, no rule findings |
| Generation: Tamil negative review | `ta`, 67 Tamil letters and no other script, no rule findings at the time |

The live Tamil reply was "சாப்பாடு குளிர்ந்து இருந்ததும் சேவை மெதுவாக இருந்ததும் வருத்தம் அளிக்கிறது. உங்கள் அனுபவத்தை மேம்படுத்த உரிய கவனம் செலுத்துவோம்." Its second sentence ("we will pay due attention to improving your experience") is a **soft commitment** that the rules missed. That was the remaining limitation of this run.
