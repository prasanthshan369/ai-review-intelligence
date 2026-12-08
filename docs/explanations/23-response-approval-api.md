# 23 — Agent 4 approval workflow, database and API

**Status:** approval workflow, PostgreSQL tables, `/response/` API, Mock GBP review import (`/response/gbp/locations`, `/response/gbp/import`), and React approval UI (`/responses`) are **Implemented**. GBP review import and GBP publishing are **Mock**. Real Gemini end to end via the API/UI is **Not live-tested** (CLI live run on 7 reviews passed on `gemini-3.5-flash-lite`).

## The story of one reply
1. ProManage uploads reviews to `/review-intelligence/jobs/excel` (Agent 3 analyses them and stores the analysis).
2. `POST /response/jobs {"review_intelligence_job_id": ...}` runs Agent 4 on those reviews in the background, reusing the stored analysis (no second Agent 3 call). Each reply is saved in PostgreSQL (`responses`) and in Qdrant (as Pending, so later replies in the same brand stay unique).
3. A manager opens the queue: `GET /response/responses?approval_status=Pending`.
4. For each reply they can:
   - **approve** → Approved; Qdrant payload updated, so it becomes a style example for future prompts;
   - **reject** (optional reason) → Rejected; it stops counting as uniqueness history;
   - **edit** → the new text is checked again (rules + uniqueness, Qdrant point replaced) and goes back to Pending, so they approve it explicitly.
5. `POST /response/responses/{id}/publish` sends an Approved reply to the publisher. Today that is the Mock GBP publisher: it returns a fake reply id and time, or fails when the store has no GBP Location ID. The result fills Publishing Status, Published Date and Error Details.
6. `GET /response/jobs/{id}/excel` downloads the PDF output sheet with the current statuses.

## Example (ABC Bank, B101)
"You charged me twice. Refund now or I'm going to consumer court!" → reply generated, Guardrail Status Flagged (Legal + Financial), Approval Pending. The manager edits it to "We're sorry about the duplicate charge. Please contact our branch team so they can look into it." → rules pass, still Pending → approve → publish → Published (Mock).

## Why these choices
- **Pure transitions + one class with side effects** (`approval.py`): the state rules are tested without Qdrant or a DB; the class adds Qdrant, embedding and publisher calls.
- **Qdrant before DB**: if Qdrant fails, nothing is saved, and the API answers 503 with only the error type.
- **Published replies are final**: they cannot be rejected, edited or regenerated.
- **Brand voice in DB** (`brand_voices`, JSON): same fields as the CLI's JSON file, so tone/templates/thresholds work in both.

## Interview line
"Every generated reply lands in a human approval queue with its guardrail findings and uniqueness score. Approve, reject or edit keeps Qdrant history in sync, and publishing goes through a Publisher interface that is mocked today and can be swapped for the real GBP API."
