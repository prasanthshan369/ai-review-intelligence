# 17 — Agent 4 Step 3: Response Uniqueness Engine

**Status:**
- Uniqueness engine: **Implemented**, unit-tested with `FakeEmbedder` and Qdrant `:memory:`.
- Gemini embeddings: the live test passed once (2 texts, 768 dims, cosine 0.69).
- `FakeEmbedder`: **Mock**, for dev and tests only.
- The attempt loop and approval status sync: **Implemented** in Steps 7 and 9 (`graph.py`, `approval.py`). *(Original Step 3 engine write-up.)*

Code: `core/agents/response_generator/uniqueness.py`, `UniquenessCheck` in `core/schemas/response.py`.

## Why not random templates
The PDF (§A, §B) rejects "simple random template selection". Templates can only vary the surface wording and still repeat across stores. Instead, every LLM draft is **measured** against real history. If it is too close, the generator gets told *what* to change and writes again. Uniqueness here is measured, not guessed.

## Three comparison scopes
| Scope | Source | Rule |
|---|---|---|
| **Brand** | Qdrant, `search_brand_history` | Same `brand_name`, any store, Pending + Approved (Rejected ignored) |
| **Store** | Qdrant, `search_store_history` | Also the same `gbp_location_id`. Skipped when the review has no location: `store_check_skipped=True`, store max 0.0 |
| **Batch** | `BatchMemory` (in-process) | Drafts accepted earlier in the current run, with the same brand / store rules |

Final values:
- `max_similarity` = the best of brand, batch-brand and store matches.
- `store_max_similarity` = the best of the store and batch-store matches, which is always ≤ `max_similarity`.
- `uniqueness_score = round(1 − max_similarity, 4)`.

**Batch memory** exists because a reply stored a second ago must already count. The PDF's "Good / Excellent / Good Staff" reviews usually arrive in the same upload. `remember()` writes each accepted draft to Qdrant as **Pending** (history is saved at generation time) *and* to `BatchMemory`. `BatchMemory` is **not concurrency-safe**: the Step 7 runner must process each brand's reviews one at a time.

## Threshold meaning
- `threshold = brand_voice.resolve_similarity_threshold(RESPONSE_SIMILARITY_THRESHOLD)`, default 0.85.
- **Unique** means `max_similarity ≤ threshold`. Regeneration happens only when similarity **exceeds** the threshold (PDF B.5).
- A brand can set a stricter (lower) or looser (higher) value in `BrandVoice.similarity_threshold`.

## Generic phrases (PDF B.7)
`find_generic_phrases(text, brand_voice.avoid_phrases)` is a lexical match after NFC + casefold + collapsed whitespace (it reuses `normalize_for_match`). It checks `DEFAULT_GENERIC_PHRASES` (for example "thank you for your valuable feedback") plus the brand's own avoid list. Any hit forces regeneration even when the embedding similarity is low:

`needs_regeneration = not result.is_unique or bool(generic_phrases)`

## Regeneration and the low-uniqueness flag
- `build_regeneration_feedback(check)` quotes the too-similar earlier reply and/or the generic phrases. It asks for a different opening, sentence structure and vocabulary while staying relevant to *this* review (B.6, B.8). It never asks for random words.
- After `RESPONSE_MAX_ATTEMPTS`, `pick_best(checks)` keeps the attempt with the lowest similarity, then the fewest generic phrases, then the earliest.
- If that attempt still fails, `low_uniqueness_reason(check, attempts=3)` returns, for example, *"Low uniqueness: similarity 0.91 exceeds threshold 0.85 after 3 attempts"*. Steps 6–7 put that into `manual_review_reasons`, so a human reviews the reply.

## Example: ABC Cafe
Two stores: Anna Nagar (`locations/anna-nagar`) and T Nagar (`locations/t-nagar`). One upload contains "Good", "Excellent" and "Good Staff".

1. **"Good" (Anna Nagar).** Qdrant and the batch are empty, so max 0.0, score 1.0, unique. `remember()` stores the reply as Pending in Qdrant and the batch.
2. **"Excellent" (Anna Nagar).** The first draft is "Thank you for your valuable feedback!":
   - It's about 0.9 similar to reply 1 (batch and store scope), *and* it contains a generic phrase, so it needs regeneration.
   - The feedback quotes reply 1 and the phrase.
   - The second draft, "It's wonderful to know you had such a great experience…", scores 0.4 and passes. It is remembered.
3. **"Good Staff" (T Nagar).** A draft close to reply 2 scores 0.88 at brand level but 0.0 at store level (T Nagar has no history). Brand scope still catches it, so it is regenerated.
4. **Rejected replies.** If a manager rejects reply 1 later, it stops counting as history.

## Interview line
"Each draft is embedded once and scored against three scopes: the brand's Qdrant history, the store's history and the current batch. It's also checked for generic phrasing. Anything above the brand's threshold, or generic, goes back to the LLM with concrete feedback. After three attempts the best one is kept and flagged for human review, so we never fall back to random templates."
