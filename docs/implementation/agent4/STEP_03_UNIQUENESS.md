# Agent 4 — Step 3: Uniqueness Engine

**Status:**
- Step-3 engine: **Implemented** (unit-tested); attempt loop later wired in [Step 7](STEP_07_GRAPH_RUNNER.md).
- `FakeEmbedder`: **Mock**.
- Gemini embeddings: live test passed once (`gemini-embedding-2`, 768 dims).
- *(Historical Step 3 snapshot below.)*

The concepts (why no random templates, what the threshold means, the ABC Cafe walkthrough) are explained in [docs/explanations/17-response-uniqueness.md](../../explanations/17-response-uniqueness.md). This file covers how the step is implemented.

## 1. Purpose and responsibilities
Decide whether a draft reply is unique enough to keep (PDF Agent 4 §A, §B). The engine:
- measures embedding similarity against brand, store and batch history
- detects generic phrasing
- produces regeneration feedback
- picks the best attempt
- explains a low-uniqueness result for human review

Out of scope here: LLM generation, prompts, guardrails, the graph, the database and the API.

## 2. Architecture and folders
```
core/embeddings/
  protocols.py        Embedder protocol
  gemini_embedder.py  GeminiEmbedder (one Content per text)
  fake_embedder.py    FakeEmbedder (Mock)
  factory.py          build_embedder(settings)  <- RESPONSE_EMBEDDING_PROVIDER
core/agents/response_generator/
  vector_store.py     ResponseVectorStore (Step 2; adds a `dimensions` property)
  uniqueness.py       UniquenessChecker, BatchMemory, pure helpers
core/schemas/response.py  UniquenessCheck (new)
```

## 3. Important classes and functions
| Name | Kind | Role |
|---|---|---|
| `UniquenessChecker(embedder, store, default_threshold)` | async, I/O | `check()` scores a draft; `remember()` saves an accepted one |
| `BatchMemory` | in-process | Accepted drafts of the current run; `max_similarity()` returns the best brand and store matches |
| `UniquenessCheck` | schema | `result`, `vector`, `most_similar_text`, `generic_phrases`, `store_check_skipped`; `needs_regeneration` |
| `find_generic_phrases(text, extra)` | pure | `DEFAULT_GENERIC_PHRASES` + `BrandVoice.avoid_phrases`, NFC/casefold/whitespace-insensitive |
| `build_uniqueness_result(brand, store, threshold)` | pure | Builds `UniquenessResult` (`score = round(1 − max, 4)`) |
| `build_regeneration_feedback(check)` | pure | Text naming the similar reply and the generic phrases, plus what to change |
| `pick_best(checks)` | pure | Index: lowest similarity, then fewest generic phrases, then earliest |
| `low_uniqueness_reason(check, attempts)` | pure | Manual-review reason after max attempts |
| `FakeEmbedder(dimensions)` | Mock | sha256-hashed bag-of-words, L2-normalized, deterministic across runs |

## 4. Three comparison scopes
- **Brand:** Qdrant top-1, same `brand_name`, Pending + Approved.
- **Store:** Qdrant top-1, also the same `gbp_location_id`. Skipped when the location is blank: `store_check_skipped=True`, store max 0.0.
- **Batch:** `BatchMemory` top matches with the same brand / store rules.
- The brand max also includes the store match, so `store_max ≤ max` always holds, even if approximate (HNSW) search on a Qdrant server missed a point.

## 5. Embedding and similarity workflow
1. `embed([draft])` is called once, and must return exactly one vector.
2. Search: brand → store (if there's a location) → batch.
3. Threshold = `brand_voice.resolve_similarity_threshold(default)`.
4. Build `UniquenessResult`; `most_similar_response_id` and `most_similar_text` come from the winning match.
5. Cosine scores are clamped to [0, 1] in both Qdrant and `BatchMemory`.

## 6. Generic phrase detection
Lexical match, not embeddings. This was your Step 3 specification. Matching reuses `core/validation/evidence.normalize_for_match`. Any match sets `needs_regeneration`, even when similarity is low.

## 7. Regeneration feedback and best-draft selection
`build_regeneration_feedback` returns `""` when the draft is acceptable. Otherwise it quotes the similar reply (with its similarity and the limit) and/or the generic phrases, and asks for a different opening, structure and vocabulary while staying relevant and concise. The loop that calls it lives in the Step 7 graph:

```
check → needs_regeneration? → feedback → regenerate   (up to RESPONSE_MAX_ATTEMPTS)
then pick_best → if it still fails: low_uniqueness_reason → manual review
```

## 8. Input → Processing → Output
- **Input:** draft text, `BrandVoice`, `brand_name`, `gbp_location_id`, `BatchMemory`
- **Processing:** embed → 3-scope search → threshold resolve → generic-phrase scan
- **Output:** `UniquenessCheck`. An accepted draft goes to `remember(StoredResponse(Pending), vector, batch)`, which writes to Qdrant and to `BatchMemory`.

## 9. Example
ABC Cafe. The batch already holds the Anna Nagar reply "We are glad our staff made your visit to ABC Cafe so pleasant, Priya!" (not yet in Qdrant). The same text drafted for another Anna Nagar review gives:
- `max_similarity = 1.0`, `store_max_similarity = 1.0`, `uniqueness_score = 0.0`
- `most_similar_response_id = <batch id>`, `needs_regeneration = True`

The feedback then quotes that reply. For a draft "Thank you for your valuable feedback, Priya!" with empty history, similarity is 0.0 but `generic_phrases = ["thank you for your valuable feedback"]`, so it is still regenerated.

## 10. Configuration and dependencies
| Setting | Default | Note |
|---|---|---|
| `RESPONSE_SIMILARITY_THRESHOLD` | 0.85 | Overridable per brand (`BrandVoice.similarity_threshold`) |
| `RESPONSE_MAX_ATTEMPTS` | 3 | Used by the Step 7 loop |
| `RESPONSE_EMBEDDING_PROVIDER` | `gemini` | `fake` selects `FakeEmbedder` (Mock); new in this step |
| `RESPONSE_EMBEDDING_MODEL` / `_DIMENSIONS` | `gemini-embedding-2` / 768 | |
| `RESPONSE_QDRANT_*` | local file `data/qdrant` | Tests use `:memory:` |

Dependencies: `qdrant-client==1.20.0` (added in Step 2) and `google-genai` (already present). No new ones.

## 11. Test results (actual)
- `tests/unit/test_response_uniqueness.py`: **29 passed**. Covers scopes, the batch duplicate, other brand, Rejected, skipped store check, store ≤ brand, threshold boundary, `BrandVoice` override, generic phrases (including avoid phrases and case/space), feedback, `pick_best`, `low_uniqueness_reason`, `remember`, and construction errors.
- `tests/unit/test_fake_embedder.py`: **7 passed**. Covers determinism, normalization, case/punctuation, ordering, errors and the factory.
- `tests/unit/test_gemini_embedder.py`: **19 passed**, including the new one-Content-per-text test.
- Full suite: `pytest -q` gives **364 passed, 17 deselected**. `mypy core`: no issues in 49 files. `ruff check .`: all checks passed.
- Live: `pytest -m live tests/integration/test_response_embedder_live.py` gave **1 passed**: 2 vectors × 768 dims, norm ≈ 1, cosine 0.6899. Its first run **failed** and exposed that `gemini-embedding-2` merges a list of strings into one embedding. Fixed by sending one `Content` per text.

## 12. Known limitations and pending items
- `BatchMemory` is not concurrency-safe. Step 7 must process same-brand reviews sequentially.
- Generic phrase matching is lexical: paraphrases of generic replies are caught only by embedding similarity against history, not by the phrase list.
- ~~Re-running the same review compared its draft with its own earlier reply.~~ Fixed in Step 4: `check(review_id=...)` excludes the same review in Qdrant and `BatchMemory`.
- `FakeEmbedder` is lexical (Mock), so its similarities don't reflect meaning.
- Not done yet: generation and prompts (Step 6), the attempt loop and runner (Step 7), and storing the approval status update (Step 9).

## 13. Next step
**Step 4 — Guardrails:** regex rules plus the optional LLM judge (`GuardrailFinding`, `LLMJudgeResult`, `GuardrailCategory`), kept separate from uniqueness.
