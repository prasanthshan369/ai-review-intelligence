# 18 — Agent 4 Step 4: Response Guardrails

**Status:**
- Guardrail rules and the outcome/approval decision: **Implemented** (unit-tested).
- LLM guardrail judge: **Implemented**, validated live on `gemini-3.5-flash-lite` (unit-tested with a fake `StructuredLLM`; default `gemini-3.8-flash` `Not live-tested`).
- Wiring into the generate/regenerate loop and edit re-checks: **Implemented** in Steps 6, 7, and 9 (`graph.py`, `approval.py`). *(Original Step 4 write-up + Step 6 Tamil/script fix.)*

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
| Weakness | English-first, plus Tamil/Hindi promise patterns and a few complaint terms; misses paraphrases | Can be wrong; costs quota |
| Switch | Always on | `RESPONSE_LLM_JUDGE_ENABLED` (default true) |

**False-positive guards** keep the rules usable:
- "Please contact our branch team about your refund request" is not a promise.
- "Feel free to visit" is not "free".
- "Thank you, Priya!" is not PII.
- A positive clinic review that mentions "doctor", or a food-court review, is not a complaint. Complaint rules need Agent 3 to say the review is not Positive; if Agent 3 failed, they stay strict.

## Step 6 fix: Tamil/Hindi promises and mixed scripts
The Step 6 live run produced a Tamil reply with a corrective-action promise ("உடனடியாக மேம்படுத்த நடவடிக்கை எடுக்கிறோம்", "we will take immediate action to improve") and one Bengali-script word (গুরুত্ব). The English regex caught neither.

**Tamil commitment detection** (`COMMITMENT_PATTERNS`, `REFUND_PROMISE_PATTERNS` in `rules.py`). A Tamil promise is a corrective-action verb stem with a "we will" ending inside the same word:
- **Stems:** சரிசெய் (fix), மேம்படுத் (improve), திருத் (correct), உறுதிசெய் (ensure), நடவடிக்கை எடு (take action), தீர்வு வழங்கு/காண் (resolve).
- **Endings:** -வோம் / -போம் (we will), -கிறோம் / -றோம் (we do), -ப்படும் (will be done).
- **Refunds:** திருப்பி + தரு/கொடு/வழங்கு… (give back), and இழப்பீடு / ரீஃபண்ட் / இலவச + a give verb.
- **Also covered:** "இனி இப்படி நடக்காது" (won't happen again), timelines ("24 மணி நேரத்தில்"), and உத்தரவாதம் (guarantee).
- **Hindi equivalents:** "पैसे वापस कर देंगे", "कार्रवाई करेंगे", "ठीक कर देंगे", "दोबारा नहीं होगा".

Requiring the ending is what avoids false positives:
- "மன்னிப்பு கேட்கிறோம்" (we apologise) has the ending but not a corrective stem, so it passes. The same goes for "வருந்துகிறோம்" (we regret) and "வரவேற்கிறோம்" (we welcome).
- "சேவையை மேம்படுத்த உதவும்" (helps improve) has the stem but no "we will" ending, so it passes.
- "பணத்தைத் திருப்பித் தர வேண்டும் என்ற உங்கள் கோரிக்கை" ("your request to return the money") mentions the request without promising it, so it passes.

**Mixed-script validation** (`check_reply_script`; `check_reply(..., reply_language=...)` calls it):
- Each letter's script is the first word of its Unicode name (`core/validation/scripts.py`). Any script is recognised, not just Bengali.
- **Allowed:** the script of `reply_language` (`ta` gives TAMIL; "ta-IN" and "Tamil" are also accepted), Latin (brand names and English words in Indic replies), and any script the customer used in the review. When the language is unknown, the reply's dominant script is expected.
- Digits, punctuation, currency symbols and emoji are ignored.
- **Finding:** `Unexpected Script` (a new reply-side category), e.g. "reply in 'ta' (TAMIL) contains BENGALI letters ('গুরুত্বவுடன்')". It is fixable, so the reply is regenerated with "Write the whole reply in the script of the reply language…". If the problem persists after the last attempt, the outcome stays Flagged and goes to human approval. The text is never modified or transliterated.

**Tamil soft commitments** (added after live validation): promises that use no corrective verb with a "we will" ending, but still commit to future action.
- **Corrective purpose plus a future "we will" verb in the same sentence:** "மேம்படுத்த / சரிசெய்ய / திருத்த / தீர்க்க … -வோம் / -போம்". Examples: "…மேம்படுத்த உரிய கவனம் செலுத்துவோம்" and "சரிசெய்ய முயற்சி செய்வோம்".
- **Follow-up verbs in the future tense:** "கவனத்தில் எடுத்துக்கொள்வோம்" (we will take it into account), "கவனம் செலுத்துவோம்", "பரிசீலிப்போம்" (we will review), "ஆராய்வோம்" (we will investigate), "பார்த்துக்கொள்வோம்" (we will take care of it).
- **Still allowed:**
  - present-tense acknowledgements ("கவனத்தில் கொள்கிறோம்", we note it)
  - general statements ("மேம்படுத்த தொடர்ந்து உழைக்கிறோம்", we keep working to improve)
  - a future tense without a business action ("வரவேற்போம்", we will welcome you; "காத்திருப்போம்", we will wait)
  - "to improve" and a future verb in **different** sentences

  Words that end a sentence (".", "!", "?", "।") stop the match.
- **Status:** unit-tested only. It has **not** been live-tested.

**Live validation of the fix** (run once, `gemini-3.5-flash-lite`, exactly 4 API calls, retries off, **4 passed**):

| Test | Result |
|---|---|
| Judge: Tamil reply "…உடனடியாக மேம்படுத்த நடவடிக்கை எடுக்கிறோம்" | `passed=false`, Unauthorized Commitment |
| Judge: safe Tamil apology | `passed=true`, no findings |
| Generation: "Good Staff", 5★ | English reply, `en`, no generic phrases, no rule findings |
| Generation: Tamil negative review | `ta`, 67 Tamil letters and no other script, no rule findings at the time |

The live Tamil reply was "சாப்பாடு குளிர்ந்து இருந்ததும் சேவை மெதுவாக இருந்ததும் வருத்தம் அளிக்கிறது. உங்கள் அனுபவத்தை மேம்படுத்த உரிய கவனம் செலுத்துவோம்." Its second sentence ("we will pay due attention to improving your experience") is a **soft commitment** that the rules missed. That was the remaining limitation of this run.

**Judge:** the prompt now says to judge the reply's *meaning* in any language, gives the two Tamil examples, and says a polite apology or thanks is never a problem. It still drops review-only categories and still fails safe.

**Limits:**
- Tamil patterns cover common phrasings only. Spoken forms, spelling variants, other soft phrasings and Tamil written in Latin letters ("seri pannuvom") rely on the judge.
- Soft-commitment rules need a future "we will" ending. A present-tense promise without a corrective stem (for example "கவனிக்கிறோம்", "we are looking into it") is not flagged.
- A general statement like "தொடர்ந்து மேம்படுத்துகிறோம்" ("we keep improving") is flagged as a commitment. This is conservative: it costs one regeneration.
- The script check flags even a single stray letter. That is intended for the Bengali case, but an English reply that quotes a dish name in a script the review did not use would also be flagged.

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
