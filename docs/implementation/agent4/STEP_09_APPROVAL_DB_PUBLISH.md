# Agent 4 — Step 9: DB migration 0002 + approval workflow + Mock GBP publisher

**Status:**
- Migration `0002_agent4_responses` (`responses`, `brand_voices`), repository, approval workflow, Qdrant status sync: **Implemented**. DB tests passed on local PostgreSQL (`pytest -m db`).
- `MockGBPPublisher`: **Mock** (no network call; nothing is posted to Google). Real GBP publishing: **Pending** (no API access).
- Real Gemini embeddings during an edit: **Not live-tested** (tests use `FakeEmbedder`).

## 1. What
| Piece | File |
|---|---|
| `PublishRequest`, `PublishResult`; new `ResponseOutput` fields `published_reply_id`, `edited`, `reviewed_at`, `rejection_reason` | `core/schemas/response.py` |
| `Publisher` protocol, `MockGBPPublisher` | `core/publishing/` |
| Pure transitions `approve`, `reject`, `apply_edit`, `ensure_editable`, `ensure_publishable`, `apply_publish_result`; `ResponseApprovalActions` (side effects) | `core/agents/response_generator/approval.py` |
| `ResponseVectorStore.set_approval_status`; `ResponseNotStoredError`, `ApprovalTransitionError` | `vector_store.py`, `errors.py` |
| `ResponseRecord`, `BrandVoiceRecord` | `api/db/models.py` |
| Migration | `migrations/versions/0002_agent4_responses.py` |
| Repository (save/replace, load, update, queue, job results, brand voices) | `api/db/response_repository.py` |

## 2. State machine
```
Approval:   Pending --approve--> Approved --publish--> Published (Published Date, reply id)
               |                    |          \--> Failed (Error Details) --publish (retry)--> ...
               |                    \--reject (undo, e.g. auto-approved)--> Rejected
               \--reject--> Rejected
Edit: allowed while Pending or Approved-and-unpublished -> always back to Pending + approval required
```
- Failed (generation) rows cannot be approved, rejected, edited or published.
- A human may approve a Flagged reply: that approval is the human sign-off the PDF asks for.
- Published replies can't be rejected, edited or regenerated (repository refuses to replace them).

## 3. Qdrant sync
- Generation stores every reply as Pending (Step 7). `sync_auto_approved` marks auto-approved replies Approved.
- Approve / reject call `set_approval_status` **before** the caller saves to PostgreSQL; a Qdrant failure raises and the DB stays unchanged.
- Rejected replies drop out of uniqueness history (`HISTORY_STATUSES`), Approved ones become prompt examples.
- Edit re-embeds the new text, re-scores uniqueness (brand/store history, the review's own old point excluded) and replaces the Qdrant point (same id, Pending).
- Re-running Agent 4 for a review replaces its DB row; `save_response_results` returns the old reply ids so the caller marks them Rejected in Qdrant.

## 4. Edit guardrails
Edited text goes through `check_review` (Agent 3 analysis) + `check_reply` rules again and gets a fresh Guardrail Status. The LLM judge is not re-run on human text. `manual_review_reasons` starts with "Edited by a human reviewer; approve the edited reply explicitly".

## 5. DB design
- `responses.id` = Qdrant point id for Success rows (random UUID for Failed rows). `review_id` unique: one current reply per review.
- PDF output fields are real columns (`generated_response`, `uniqueness_score`, statuses, `published_at`, `error_details`); `reply` / `uniqueness` JSONB keep the full domain objects so `ResponseOutput` round-trips exactly (tested).
- Check constraints on status values; indexes on `job_id`, `approval_status`.
- `brand_voices.config` JSONB = `BrandVoice` fields except `brand_name`, validated on read and write.
- Agent 4 jobs use `jobs.type = "response"`; the frozen `"agent3"` value is unchanged.

## 6. Tests
- `tests/unit/test_response_approval.py` (22): every transition, invalid states, Qdrant sync, missing point, auto-approve sync, edit (refund promise gets Flagged, clean edit Passed), publish success/missing location/not approved, dimension mismatch.
- `tests/unit/test_mock_publisher.py` (6), `test_response_vector_store.py` (+2 for `set_approval_status`).
- `tests/integration/test_db_responses.py` (7, `@pytest.mark.db`): migration, round trip, re-run replace, workflow updates + queue filter, published not replaceable, not found, brand voice upsert/load.

## 7. Limitations
- Mock publisher only; it fails a blank GBP Location ID like the real API would need a location.
- Qdrant then DB is not one transaction: if the DB commit fails after a Qdrant update, statuses can drift (logged; re-approving fixes it).
- No user accounts: `reviewed_at` is stored, not who reviewed (no auth in scope).
