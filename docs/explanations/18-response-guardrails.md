# 18 — Agent 4 Step 4: Response Guardrails

**Status:**
- Guardrail rules and the outcome/approval decision: **Implemented** (unit-tested).
- LLM guardrail judge: **Implemented**, **Not live-tested** (unit-tested with a fake `StructuredLLM`).
- Wiring into the generate/regenerate loop: **Pending** (Steps 6–7).

*Step 6 update: the judge judges only the reply. Legal, Medical and Financial Complaint findings from the judge are dropped, because review rules own them (see [20-response-generation.md](20-response-generation.md#judge-fix-step-4-code)).*

Guardrails are separate from uniqueness. Uniqueness asks whether the reply is *too similar* to earlier ones (embeddings). Guardrails ask whether the reply is *safe and appropriate* (regex rules plus an optional LLM judge).

## Two checks
| Check | Code | Looks at | Effect |
|---|---|---|---|
| **Review check** (input side) | `rules.check_review(review, analysis)` | The customer's review and Agent 3 signals | Legal / medical / financial complaint, abusive language, PII in the review. **Never fixable**: the case always goes to a human. |
| **Reply check** (output side) | `rules.check_reply(reply, review_text=...)` and optional `run_guardrail_judge` | The drafted reply | Refund promise, unauthorized commitment, PII, internal process, promotion, arguing, abuse. **Fixable**: regenerate with `build_guardrail_feedback` |

`evaluate_guardrails` merges both checks plus the judge into a `GuardrailOutcome`:
- `status` is Flagged exactly when there's at least one finding.
- Flagged means `approval_required`.
- Findings are deduplicated by (source, category).
- Reasons read like "Legal Complaint: review mentions 'consumer court'".

`has_refund_request(review_text)` is deliberately **not** a finding. It tells the Step 6 prompt "do not promise a refund".

## Example: the bank complaint
Review: *"You charged me twice. Refund now or I'm going to consumer court!"* (Agent 3 sentiment: Negative)
- **Review check:** Legal Complaint ("consumer court") and Financial Complaint ("charged me twice"). `has_refund_request` is true.
- **Bad draft:** "Sorry! We will refund you within 24 hours." The reply check finds a Refund or Compensation Promise ("we will refund") and an Unauthorized Commitment ("within 24 hours"). Both are fixable, so the feedback is *"Remove the refund or compensation promise; invite the customer to contact the team instead; do not commit to fixes, guarantees or timelines."*
- **Good draft:** "We're sorry for the trouble with the duplicate charge. Please contact our branch team so they can look into it for you." The reply check passes.
- **Outcome:** the status is still **Flagged**, because the legal and financial findings come from the review. Approval is **required**, so the reply goes to a human.

## Regex rules vs the LLM judge
| | Regex rules (`core/guardrails/rules.py`) | LLM judge (`nodes/guardrail_judge.py`) |
|---|---|---|
| Cost and speed | Free, instant, deterministic | One Gemini call per reply |
| Strength | Exact patterns: phone/email/Aadhaar/PAN, "we will refund", "within 24 hours", "#1" | Meaning: arguing, invented facts, tone towards angry customers, wrong handling per sentiment |
| Weakness | English-first with a few Tamil/Hindi terms; misses paraphrases | Can be wrong; costs quota |
| Switch | Always on | `RESPONSE_LLM_JUDGE_ENABLED` (default true) |

**False-positive guards** keep the rules usable:
- "Please contact our branch team about your refund request" is not a promise.
- "Feel free to visit" is not "free".
- "Thank you, Priya!" is not PII.
- A positive clinic review that mentions "doctor", or a food-court review, is not a complaint. Complaint rules need Agent 3 to say the review is not Positive; if Agent 3 failed, they stay strict.

## Fail-safe
If the judge is enabled but fails (any `LLMError`), the caller passes `judge_error="<error type>"`. The status then comes from the rules alone, but `approval_required=True` with the reason *"LLM guardrail judge unavailable: LLMTimeoutError"*. A judge outage never lets a reply through silently.

## Approval rule (`decide_approval`) mapped to PDF section C
| Situation | PDF section C row | Decision |
|---|---|---|
| Positive review, Passed, unique, auto-approve on (brand or global) | Positive review: appreciate naturally | **Auto-approved** |
| Positive review, auto-approve off (default) | Positive review | Pending (routine) |
| Neutral review | (not listed) | Pending (routine) |
| Negative review | Negative review: acknowledge professionally | **Approval required** |
| Mixed review | Mixed review: appreciate and address | **Approval required** |
| Angry customer / arguing reply | Angry customer: no arguing | Flagged (Argumentative) → **required** |
| Refund promised in reply | Refund request: no unauthorized promise | Flagged → regenerate → **required** |
| Legal complaint | Legal complaint: flag for manual approval | Flagged → **required** |
| Medical / financial complaint | Medical/financial: require human review | Flagged → **required** |
| Abusive language | Abusive language: stay professional | Flagged → **required** |
| Personal information | Personal information: never expose | Flagged → **required** |
| Invented facts | Fake/unsupported claims | LLM judge (Unsupported Claim) → **required** |
| Low uniqueness after max attempts | §B | **Required** |
| Judge unavailable | — (fail-safe) | **Required** |

`BrandVoice.auto_approve_positive` overrides `RESPONSE_AUTO_APPROVE_POSITIVE` (default false) for each brand.

## Interview line
"Guardrails run twice: on the review, to route legal, medical, financial, abusive or PII cases to a human, and on the reply, to catch refund promises, commitments, PII, internal details, promotion and arguing. Cheap regex rules catch exact patterns and an optional LLM judge catches meaning. Reply problems are fed back for regeneration, and if the judge fails the reply goes to a human instead of passing silently."
