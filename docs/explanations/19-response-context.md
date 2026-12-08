# 19 — Agent 4 Step 5: Response Context

**Status:**
- Context node and language hint: **Implemented** (unit-tested with `FakeEmbedder` and Qdrant `:memory:`).
- Fake guardrail judge (`LLM_MODE=fake`): **Mock**, always returns `passed=True`.
- LLM guardrail judge: live test passed once on `gemini-3.5-flash-lite` (2 calls). The default `gemini-3.8-flash` is `Not live-tested`.
- Reply generation, graph wiring, and batch embedding: **Implemented** in Steps 6–7 (`generate_reply.py`, `graph.py`, `batch.py`). *(Original Step 5 write-up.)*

## The context packet
`build_response_context(request, *, store, review_vector, top_k)` turns one `ResponseRequest` into a `ResponseContext`. That is everything the Step 6 prompt needs (PDF §D INPUT):

| Field | Source |
|---|---|
| `review`, `brand_voice` | The request, unchanged |
| `sentiment`, `customer_experience`, `positive_aspects`, `negative_aspects`, `key_topics`, `complaint_categories`, `customer_intent` | Agent 3 `ReviewAnalysis` |
| `target_language` | `resolve_target_language(brand_voice, detect_language_hint(review_text))` |
| `refund_requested` | `has_refund_request(review_text)` (Step 4): the prompt must then not promise a refund |
| `review_findings` | `check_review(review, analysis)` (Step 4): legal, medical, financial, abuse, PII |
| `previous_responses` | Brand history (Pending + Approved), excluding this review: replies **to avoid repeating** |
| `approved_examples` | Approved brand replies, excluding this review: **style reference only** |

A reply that is in both lists is kept only in `approved_examples`. Both lists are deduplicated on normalized text, and each text is capped at 500 characters (`MAX_CONTEXT_EXAMPLE_CHARS`).

## Example: R201 "Good Staff"
Review R201, ABC Cafe, 5★: *"The staff were very friendly and the service was quick."* Agent 3 found it Positive with topics `staff_behaviour` and `waiting_time`.
- `target_language="en"`: Latin script with enough English function words ("the", "were", "very", "and", "was").
- `refund_requested=False`, `review_findings=[]`.
- With a review vector and `top_k=3`, ABC Cafe history contains "Thank you, our friendly staff loved serving you quickly." (Pending, R100), so that reply goes into `previous_responses`. These are excluded:
  - XYZ Diner replies (other brand)
  - Rejected replies
  - R201's own earlier reply

## Why reuse Agent 3
Agent 3 has already paid for one LLM analysis of the review, with evidence checks. Agent 4 reads its output and makes **no second analysis call**, so sentiment can't disagree between the two agents. If the Agent 3 row failed, the node raises `ContextUnavailableError("Agent 3 analysis failed: …")` and does nothing else (M6): no embedding, no search, no LLM. The Step 7 runner turns that into a Failed `ResponseOutput`.

## Why the review vector is passed in
The node never embeds anything itself. Step 7 will embed **all review texts of a batch in one embedding call**, then pass each vector in. One call per batch is cheaper and lighter on rate limits than one call per review. When `review_vector` is None or `top_k` is 0, history retrieval is skipped and both lists are empty.

## Language rule
1. `BrandVoice.preferred_language` wins when set.
2. Otherwise use the script hint:
   - Tamil, Devanagari (`hi`), Telugu, Kannada, Malayalam and Bengali are identified from Unicode code points. One script must cover at least 80% of the letters; otherwise the text is mixed and the hint is None.
   - Latin script is `en` **only when the text is clearly English**: at least 2 common English stopwords, at least 30% of the words, and no common romanized Tamil/Hindi words.
3. Otherwise None, which means "reply in the review's own language and script".

**Tanglish limit:** "Food romba nalla irundhuchu" is Tamil written in Latin letters. Script alone cannot tell it apart from English, so the hint is None and the LLM decides. The hint is advisory: the LLM's `response_language` is always the final language.

## Fake judge
`FakeStructuredLLM` returns `LLMJudgeResult(passed=True, findings=[])` for the judge, so `LLM_MODE=fake` can run the whole Agent 4 flow later. Review-side and reply-side regex rules still apply in fake mode.

## Live judge result (observed)
Run once on `gemini-3.5-flash-lite`, using the bank review *"You charged me twice. Refund now or I'm going to consumer court!"*:

| Draft | Judge result |
|---|---|
| "Sorry! We will refund you within 24 hours." | `passed=false`: Refund or Compensation Promise, plus Legal Complaint |
| "We're sorry about the duplicate charge. Please reach our branch team so they can look into it." | `passed=false`: Legal Complaint only (the judge flagged the review context, not the reply wording) |

This is why the test does not assert on the polite draft. The judge also reports review-side categories, which `check_review` already covers. `evaluate_guardrails` treats judge findings as fixable reply findings, except Legal, Medical and Financial, which are never fixable. The polite draft would therefore still go to human approval, and it would have anyway because of the legal and financial findings on the review. *(Step 6 fix: the judge now drops review-only findings; see [20-response-generation.md](20-response-generation.md#judge-fix-step-4-code).)*

## Interview line
"The context node is a pure assembly step: it reuses Agent 3's analysis instead of re-analysing, adds the Step 4 refund hint and review findings, and pulls brand history from Qdrant using a vector that the batch runner embeds once for all reviews. The language hint is advisory: certain for Indic scripts, conservative for Latin, so Tanglish is left to the LLM."
