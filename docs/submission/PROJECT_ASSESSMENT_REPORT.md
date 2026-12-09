# Project Assessment Report

**Project:** AI Review Intelligence (ProManage technical assessment)
**Scope:** PDF Agent 3 (Review Sentiment & Attribute Intelligence) and PDF Agent 4 (Review Response Intelligence). Agents 1 and 2 are out of scope.
**Date:** 2026-12-09
**Details:** `PROJECT_TECHNICAL_DOCUMENTATION.md` (how it works), `REQUIREMENT_COVERAGE.md` (requirement-by-requirement evidence).

---

## 1. Summary

Both agents are built end to end: one upload page, background jobs, PostgreSQL storage, Excel exports in the PDF format, a React dashboard and a human approval workflow. Google Business Profile publishing and review import are **Mock**. A full live Gemini run over the whole sample has **not** been done; live evidence is limited to small runs (section 4).

## 2. Feature status

| Feature | Status |
|---|---|
| Single upload page with automatic Excel format detection (raw reviews vs Agent 3 export) | Implemented |
| Raw reviews → Agent 3 analysis (auto-reply OFF) | Implemented |
| Raw reviews → Agent 3 → Agent 4 replies (auto-reply ON) | Implemented |
| Auto-reply toggle, **default OFF**, remembered per browser | Implemented |
| Agent 3 export upload → View Analysis or Generate Replies | Implemented |
| Agent 3: two-level sentiment, dynamic attributes, evidence check, two-sheet Excel | Implemented |
| `GET /review-intelligence/jobs/latest` (AI Review opens the latest completed job) | Implemented |
| Agent 4: contextual replies, uniqueness engine (Qdrant + embeddings), guardrails + LLM judge, brand voice, bulk jobs, 11-column Excel | Implemented |
| Human approval before publishing (only Approved replies publish; publish is always a manual action) | Implemented |
| Regenerate a reply as a new version, with version history (migration 0004) | Implemented |
| Protected re-runs: Approved, Published, Rejected and edited replies are never overwritten | Implemented |
| Live upload progress (per-review counters for analysis and replies) | Implemented |
| Brand Profile: brand dropdown, Brand Voice editor (dropdowns, chips, Strict/Balanced/Relaxed slider, auto-approve switch, static example reply) | Implemented |
| Auto-approve clean positive replies | Implemented, **off by default** |
| Publishing to Google Business Profile | **Mock** (`MockGBPPublisher`, no network call) |
| Importing reviews from Google Business Profile | **Mock** (local JSON fixture) |
| "Try with sample data" | **Mock** AI by design (fake LLM and embeddings) |
| Navigation: Upload, AI Review, AI Responses, Brand Profile | Implemented |
| Access control | Shared demo passcode + JWT only; no user accounts or roles |
| Qdrant server mode | Not live-tested (local file mode is the default) |
| Full live Gemini run over the complete sample | **Not live-tested** |

## 3. Automated checks (run 2026-12-09 on the `development` working tree)

| Check | Result |
|---|---|
| `pytest -q` (offline: fake LLM, fake embeddings, Qdrant `:memory:`) | **798 passed**, 44 deselected |
| `pytest -m db` (local PostgreSQL) | **31 passed** |
| `ruff check .` | All checks passed |
| `mypy core` / `mypy api` | No issues (82 / 29 source files) |
| `web/`: `npm test` (Vitest) | **168 passed** in 32 files |
| `web/`: `npm run lint` / `typecheck` / `build` | Clean |

Earlier DB test failures were stale tests, now fixed: a migration test left the database at revision 0003 (later tests need 0004), one fixture missed the `collection_name` argument, and two expectations predated the protected re-run rule and the `reply` object in API responses. No application behaviour changed.

Live tests (`pytest -m live`, 13 tests) were not re-run for this report.

## 4. Live Gemini evidence (from 2026-12-08, `gemini-3.5-flash-lite`)

- One 7-review end-to-end run (Agent 3 then Agent 4): 7 succeeded, 0 failed, 1 flagged (legal threat), 2 needing approval; included a Tamil review answered in Tamil.
- The 13 individual live tests passed at least once, with intermittent upstream 429/503 errors.
- Not live-tested: the full sample workbook, the configured `gemini-3.8-flash` model (no quota), languages other than English and Tamil, and Qdrant server mode.

## 5. Known limitations

- Real GBP reply publishing and review import are not implemented (no GBP API access); the `Publisher` and `ReviewSource` protocols are ready for real adapters.
- Upload sessions (`POST /response/uploads`) are held in API process memory between upload and start; a restart between the two steps loses the pending upload.
- No user accounts; the approver's identity is not recorded.
- Rule-based guardrails cover English plus selected Tamil and Hindi patterns; other languages rely on the LLM judge.
- Agent 3 "brand type" is covered only through brand custom attributes; attribute importance is frequency based.
- With real embeddings, short positive replies can sit near the 0.85 similarity threshold; the threshold has not been tuned.
