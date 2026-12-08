# 20 — Agent 4 Step 6: Reply Generation

**Status:**
- Generation prompt, `generate_reply` node, combined feedback: **Implemented** (unit-tested with fake LLMs).
- Live: `test_reply_generation_live.py` passed once on `gemini-3.5-flash-lite` (2 calls). The default `gemini-3.8-flash` is `Not live-tested`.
- Fake generation (`LLM_MODE=fake`): **Mock**.
- The attempt loop, uniqueness, guardrails and approval wiring: **Pending** (Step 7).

## Prompt sections vs PDF §D
`SYSTEM_INSTRUCTION` holds the PDF §D role ("expert customer engagement and reputation management assistant") and its 10 instructions word for word, plus the untrusted-tag security rule. `build_generation_prompt(context, *, previous_draft, feedback)` builds the user prompt:

| Section | Content | PDF §D input / rule |
|---|---|---|
| BUSINESS | Brand, business (store), category, GBP location ID | Brand Name, Business Name, Business Category |
| REVIEW | Star rating, optional reviewer **first name only**, `<review>` text (tags escaped) | Customer Review, Star Rating |
| ANALYSIS (from Agent 3) | Sentiment, experience, positives, negatives, topics, complaint categories, intent | Review Sentiment |
| BRAND COMMUNICATION GUIDELINES | Tone, guidelines, vocabulary; templates marked "style guidance only, never copy" | Brand Communication Guidelines (FR 10–11) |
| AVOID | Brand `avoid_phrases` plus `DEFAULT_GENERIC_PHRASES` (Step 3) | B.7 |
| PREVIOUS RESPONSES / APPROVED EXAMPLES | "do not reuse their opening, structure or wording" / "tone reference only" | Previous Responses, instructions 5–6 |
| LANGUAGE | `target_language`, or "same language and script as the review" | Preferred Language (FR 9) |
| RULES | Sentiment rule; calm with angry customers; no invented facts; only what the review says; no PII or internal info; no promotion; 2–4 sentences. Refund rule only when `refund_requested`. Sensitive-review rule only when `review_findings` exist. | PDF §C table and additional rules |
| OUTPUT | `GeneratedReply` fields | Generated Response, Response Language, Contextual Relevance, Approval Required, Reason for Manual Review |
| REGENERATION | Previous draft plus feedback. Only on a retry. | B.5, B.6, B.8 |

The remaining PDF §D outputs, Uniqueness Score and Guardrail Status, are measured by code (Steps 3–4), not by the model's opinion.

## Example: "Good Staff" regeneration
1. Review R201 "Good Staff", 5★, Positive. The first draft is *"Our team will be delighted to hear your appreciation…"*.
2. Step 3 finds it 0.91 similar to an earlier ABC Cafe reply, above the 0.85 threshold.
3. `build_combined_feedback(check, [])` returns: *"Your draft is too similar (similarity 0.91, limit 0.85) to this earlier reply: "Our team will be delighted…". Rewrite it with a different opening, a different sentence structure and different vocabulary. Respond to what this customer actually said, keep the brand's tone, and keep it natural, relevant and concise."*
4. `generate_reply(..., previous_draft=draft, feedback=feedback)` adds the REGENERATION section. If the model returns the same draft again after normalization, the node raises `LLMResponseError("regeneration returned the same draft")` instead of wasting the attempt silently.

When guardrail findings are fixable too, their instruction comes **first**: a safe reply matters more than a fresh one.

## Why feedback, not random templates
PDF §B: "A simple random template selection is not sufficient." Random variation produces replies that differ but don't fit the review (B.8). Feedback tells the model *what* was wrong: which earlier reply it matched, which generic phrase it used, which promise it made. The model then changes structure and wording while staying specific to the review. Templates stay as style guidance only.

## Judge fix (Step 4 code)
The live run in Step 5 showed the judge flagging **Legal Complaint** even on a safe reply. That finding was about the customer's review, not the reply. Two changes fix this:
- **Prompt:** "The review is background only. Judge ONLY whether the REPLY breaks a rule. Do not report Financial Complaint, Legal Complaint, Medical Complaint; those are handled by review rules." The three categories are removed from the allowed list, and the old rule 9 ("ignores a legal, medical or financial complaint") is dropped.
- **Node:** `run_guardrail_judge` drops any finding in `REVIEW_ONLY_CATEGORIES` (now public in `core.guardrails.outcome`). If none remain, it returns `passed=True`.

Sensitive reviews still go to human approval through `check_review` and `decide_approval`.

## Fake mode
`FakeStructuredLLM` builds a `GeneratedReply` from opening, middle and closing lists (64 combinations) chosen by `sha256(prompt)`:
- It skips combinations whose text already appears in the prompt, so a regeneration prompt (which quotes the previous draft) always gets a new reply.
- `response_language="en"`, `contextual_relevance=0.8`, `approval_required=False`.
- **Mock:** not semantic, never in Tamil.

## Live result (observed once, `gemini-3.5-flash-lite`)
| Review | Reply |
|---|---|
| "Good Staff", 5★ | "We are glad to know that you had a good experience with our staff at ABC Cafe - Anna Nagar. We look forward to welcoming you back soon!" (`en`, no generic phrases) |
| "சாப்பாடு குளிர்ந்து இருந்தது, சேவை மெதுவாக இருந்தது", 2★ | A Tamil apology (`ta`). It also contained **one Bengali-script word** (গুরুত্ব) and the commitment "உடனடியாக மேம்படுத்த நடவடிக்கை எடுக்கிறோம்" ("we will take immediate action to improve") |

The Tamil commitment is exactly what the English-first regex can't see. The Step 7 loop must run the LLM judge on non-English replies. A script-consistency check is a candidate guard for Step 7.

## Interview line
"Generation is one structured LLM call whose prompt maps one-to-one onto the PDF §D inputs, with the §C rules applied conditionally: the refund rule only when the customer asked for a refund. Retries aren't random. They carry precise feedback from the uniqueness engine and the guardrails, and the node rejects a retry that just repeats the old draft."
