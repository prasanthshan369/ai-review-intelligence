# Part 8: Evidence validator — Review Sentiment & Attribute Intelligence (Agent 3)

Date: 2026-12-07. Status: implemented, unit-tested, and wired into the Agent 3 LangGraph pipeline in Step 8 (see [09-agent3-graph.md](09-agent3-graph.md)).

## What it is
- `core/validation/evidence.py`: deterministic validator (`check_evidence`, `check_all`, `normalize_for_match`) checking that every Node 2 `AttributeSentiment.evidence` quote appears verbatim in the original review.
- `core/agents/review_intelligence/nodes/evidence_check.py`: bounded correction node (`validate_and_correct`) returning an `EvidenceOutcome` of validated attributes, dropped checks, and correction attempts.

## Where it fits in Agent 3
- Runs immediately after Node 2 attribute extraction and before batch aggregation or Excel export (wired as the `evidence_check` node in `core/agents/review_intelligence/graph.py` in Step 8).

## Matching rule
1. Strip outer whitespace and surrounding quote characters; blank evidence becomes `Missing`.
2. Normalize both review and evidence via `unicodedata.normalize("NFC", text)`, collapsing all whitespace runs to single spaces, stripping, and `casefold()` (blank normalized evidence becomes `Missing`).
3. Check the normalized substring first: if normalized evidence appears in the normalized review, return `Valid` (so reviews that literally include `...` or `…` pass when quoted verbatim).
4. Only when not found in the review: if the quote contains `...` or `…`, return `Invalid` (`"truncated"`); otherwise return `Invalid` (`"not found in review"`). Tamil has no letter case, so `casefold()` leaves Tamil characters unchanged while NFC handles composed/decomposed Unicode equivalence.

## Bounded retry and drop policy
- If all attributes pass, `validate_and_correct` makes zero LLM calls.
- Otherwise, up to `EVIDENCE_CORRECTION_RETRIES` (default `1`), it formats a `correction_note` via `build_evidence_correction_note` (`core/agents/review_intelligence/prompts/attribute_level.py`) listing only the failing `attribute_id`s and re-calls Node 2 (`analyze_attributes`), instructing the model to copy verbatim evidence in the original language or omit the attribute.
- Previously valid attributes stay unchanged; only previously failing IDs that become `Valid` are accepted.
- After each correction round, any failing `attribute_id` omitted by the model is moved straight into `EvidenceOutcome.dropped` with `reason="omitted on correction"` and is not retried in subsequent rounds.
- Attributes still failing after the retry limit (or if `LLMError` occurs during correction) are dropped into `EvidenceOutcome.dropped` with status and reason rather than failing the whole review.

## Why deterministic substring instead of fuzzy matching
Fuzzy similarity can pass hallucinated paraphrases, translated quotes, or altered numbers/negations. Requiring a normalized verbatim substring guarantees every kept sentiment is grounded in exact customer words.
