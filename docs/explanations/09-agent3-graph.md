# Part 9: Review Sentiment & Attribute Intelligence (Agent 3) — LangGraph Orchestration

Date: 2026-12-07 (updated 2026-12-08). Status: **Implemented** and unit-tested (`pytest -q`: `798 passed, 44 deselected` on 2026-12-09). Live Gemini execution passed on 7 reviews using `gemini-3.5-flash-lite` (see [COMPLIANCE_AUDIT.md](../implementation/COMPLIANCE_AUDIT.md)); default `gemini-3.8-flash` and `test_review_intelligence_live.py` remain `Not live-tested`. **Review Response Intelligence Agent (Agent 4)** is also **Implemented** (see [21-response-graph-runner.md](21-response-graph-runner.md)).

## Graph flow

```mermaid
flowchart LR
  S([START]) --> N1[review_level]
  N1 -->|error| E([END])
  N1 -->|ok| N2[attribute_level]
  N2 -->|error| E
  N2 -->|ok| EV[evidence_check]
  EV --> E
```

- Built via `build_review_intelligence_graph(llm, max_corrections=...)` in `core/agents/review_intelligence/graph.py` and executed via `run_agent3(review, catalog, graph)` in `core/agents/review_intelligence/runner.py`.

## State fields (`Agent3State`)
- Inputs: `review`, `category`, `catalog_attributes`.
- Node outputs: `review_analysis`, `attributes`, `evidence_issues`, `correction_attempts`.
- Short-circuit error field: `error` (`"<ErrorType>: <message>"`).

## Failure and output rules
- **Expected `LLMError`**: `review_level` and `attribute_level` catch only `LLMError`, redact any echoed review text, record `error` on state, and route via conditional edge to `END`. `run_agent3` returns `Agent3Output(status=Failed, error=...)` with empty `attributes`.
- **Unexpected errors**: Non-`LLMError` exceptions (`RuntimeError`, `TypeError`, etc.) are not caught so programming bugs surface loudly.
- **Dropped evidence**: `evidence_check` runs `validate_and_correct` (which catches `LLMError` on retries internally), keeps valid attributes, formats dropped checks into `evidence_issues` (e.g. `"pricing: Invalid (not found in review)"`), and returns `status=Success`.
- **Improvement areas**: `run_agent3` collects unique non-empty `recommended_improvement_area` strings from `Negative` and `Mixed` attributes in appearance order.

## Interview line
"Agent 3 runs a three-node LangGraph pipeline—review-level analysis, attribute extraction, and deterministic evidence validation—short-circuiting cleanly on `LLMError` into `RowStatus.Failed` while letting programming bugs raise."
