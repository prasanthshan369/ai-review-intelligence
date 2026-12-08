# Part 3: Agent 4 flow (unique review replies)

Date: 2026-12-07 (concept walkthrough — **Implemented** in `core/agents/response_generator/`).

Example: Brand "ABC Cafe", Chennai store. Reviews in one batch: "Good", "Excellent", "Nice service".

## Steps
1. Context: brand tone/instructions + Agent 3 result (sentiment, attributes).
2. Fetch similar past replies from Qdrant (same store + same brand), give them in the prompt as "don't repeat these".
3. Generate reply with Gemini, in the review's language.
4. Embed + compare: Qdrant search (store, then brand) + other replies in the same batch.
5. Uniqueness Score = 1 - highest similarity. E.g. 0.92 similar to "Thank you for your valuable feedback!" -> score 0.08 -> too similar (threshold 0.85 similarity, configurable per brand).
6. Regenerate with feedback ("too close to X, change opening/structure/words"). Max 3 tries. Still similar -> keep best, flag for human review.
7. Guardrails + approval (Part 4) -> mock publish.
8. Save the kept final reply into Qdrant at generation time as `Pending` (so subsequent same-brand reviews immediately avoid repeating it); `Rejected` replies drop out of uniqueness searches, and `Approved` replies serve as prompt style examples.

## Example result
- Good -> "We appreciate you taking the time to share this. It means a lot to our team!"
- Excellent -> "So glad your visit went so well. We look forward to having you back!"
- Nice service -> "Great service is what we aim for every day. Happy it showed!"

## Interview line
"Every reply is embedded and checked against the same store's and brand's past replies in Qdrant. Above the threshold, it regenerates with feedback, not random templates."
