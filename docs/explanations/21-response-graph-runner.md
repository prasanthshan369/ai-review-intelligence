# 21 — Agent 4 Step 7: Graph + Bulk Runner

**Status:**
- LangGraph attempt loop, single-review runner, bulk runner, dependencies factory: **Implemented**. Unit-tested with a scripted fake LLM, `FakeEmbedder` and Qdrant `:memory:`, plus a fake-mode pipeline test.
- Full pipeline with real Gemini: validated once on 7 reviews using `gemini-3.5-flash-lite` + `gemini-embedding-2` (default `gemini-3.8-flash` hit `429` and stays **Not live-tested**).
- Excel, DB, API, and approval UI: **Implemented** in Steps 8–10 and Frontend F0–F5 (GBP import/publish remain **Mock**). *(Original Step 7 write-up.)*

## Flow
```
run_response_batch(requests)
  ├─ reject duplicate review_id
  ├─ store.ensure_collection()                     (once)
  ├─ embedder.embed(all review texts)              (ONE call; on failure every row is Failed)
  ├─ BatchMemory()                                 (one per run)
  └─ per brand (concurrently, ≤ RESPONSE_CONCURRENCY):
       per review of that brand (sequentially):
         graph: context ─► generate ─► evaluate ─┬─► generate  (problems and attempt < max)
                   │           │            │    └─► finalize ─► END
                   └─ error ───┴─ error ────┴─► END  (Failed row, nothing stored)
```

| Node | Does | LLM calls |
|---|---|---|
| `context` | `build_response_context` (Step 5) with the review vector passed in | 0 |
| `generate` | `generate_reply` (Step 6). On a retry: the previous draft plus `build_combined_feedback` | 1 |
| `evaluate` | 1. `checker.check` (uniqueness)<br>2. `check_reply` (rules and script)<br>3. the judge, only if 1 and 2 are clean | 0 or 1 |
| `finalize` | `select_final_attempt`, then `build_final_output` (guardrails and approval), then `remember` the kept reply | 0 |

Routing after `evaluate`: regenerate when the attempt `needs_regeneration` (a uniqueness problem or any reply finding) **and** fewer than `RESPONSE_MAX_ATTEMPTS` attempts exist. Otherwise finalize.

## Example: ABC Cafe (PDF §A)
Five reviews for one store: "Good", "Excellent", "Good Staff", "Nice Service", "Very Good Experience".
1. All 5 review texts are embedded in one call.
2. They run in input order because they share a brand.
3. Each kept reply goes into Qdrant and `BatchMemory`. Review 2's context and uniqueness check therefore already see review 1's reply, and so on.
4. A draft too close to an earlier one (above 0.85) is regenerated with feedback that quotes the similar reply.

The fake-mode pipeline test gives 5 Success rows, 5 distinct replies, uniqueness scores, and all Pending.

The bank review ("You charged me twice… consumer court!") gives Success with Flagged status (Legal and Financial complaint) and approval required.

## Design decisions
- **Same brand runs sequentially.** `BatchMemory` is not concurrency-safe. More importantly, in-batch uniqueness depends on order: the second "Good" reply must see the first. Different brands share no history, so they run concurrently under a semaphore.
- **The judge runs last.** It is the only optional LLM call. Uniqueness, rules and script checks are free, so a draft that will be regenerated anyway never costs a judge call. A draft that skipped the judge is either regenerated or, on the last attempt, already Flagged or low-uniqueness, so it requires approval.
- **The judge always runs for non-English replies**, even when `RESPONSE_LLM_JUDGE_ENABLED=false` (`should_run_judge`). The regex rules are English-first plus some Tamil/Hindi, so only the judge reads meaning in other languages.
- **Only the final reply is stored, once.** Intermediate drafts were rejected; storing them would pollute brand history and make later replies "too similar" to text nobody published. It is stored as Pending (D4), with the same UUID as `ResponseOutput.response_id`.
- **Final pick** (`select_final_attempt`): prefer attempts with no fixable reply findings, then the lowest similarity and fewest generic phrases (`pick_best`), then the earliest. A safe but repetitive reply beats a unique but unsafe one.
- **Approval** (`build_final_output`):
  - `evaluate_guardrails` combines the review findings with the kept attempt's reply findings and any judge error.
  - `decide_approval` (sentiment, Flagged status, low uniqueness) runs next. Its generic low-uniqueness reason is replaced by the detailed `low_uniqueness_reason` ("similarity 0.92 exceeds threshold 0.85 after 3 attempts").
  - The model's own `approval_required` and reason are ORed in (PDF §D).
  - Auto-approve happens only for Positive and Passed replies, when the brand or global flag allows it.
- **Failures:**
  - A failed Agent 3 row gives "Agent 3 analysis failed: …" with no LLM, embedding or Qdrant call.
  - A first-attempt generation `LLMError` gives "Generation failed: LLMRateLimitError".
  - A failed **retry** keeps the earlier attempts and finalizes. A usable draft is not thrown away; it is already problematic, so it requires approval.
  - Uniqueness, embedding or store errors give "Uniqueness check failed: …" or "Storing response failed: …".
  - A failed review-embedding call fails every row with "Embedding failed: …".
  - A Failed row never writes to Qdrant.
  - Logs carry review IDs, counts and error types only, never review or reply text.

## Multi-language guardrails
- **Script check:** `check_reply` receives `reply_language=draft.response_language`, so `check_reply_script` runs on every attempt. Letters from an unexpected script give `Unexpected Script`, which is fixable and triggers regeneration.
- **Not renamed:** the Step 7 brief proposed a `LanguageMismatch` category. The approved, committed `Unexpected Script` check (3d44536) already covers it, so it was kept, by decision.
- **Judge policy:** `should_run_judge` makes the judge run for every non-English reply.

## Interview line
"Each review runs through a small LangGraph loop: context, generate, then evaluate with the cheap checks first and the LLM judge last, regenerating with precise feedback up to a limit. Only the reply we keep is written to Qdrant. The bulk runner embeds all reviews in one call, runs same-brand reviews in order so each sees the previous replies, and runs different brands concurrently."
