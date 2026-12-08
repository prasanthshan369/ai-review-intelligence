# Agent 4 — Step 2: Embedder + Qdrant

**Status:** Implemented (subsequently wired into Uniqueness, Graph, and Approval Sync in Steps 3, 7, and 9).

This file is an index for the step-by-step folder. The full write-up lives in
[docs/explanations/16-response-embedder-qdrant.md](../../explanations/16-response-embedder-qdrant.md); it is linked, not copied.

- **Code:** `core/embeddings/` (`protocols.py`, `gemini_embedder.py`; `fake_embedder.py` and `factory.py` were added in Step 3), `core/agents/response_generator/vector_store.py`, `errors.py`
- **Tests:** `tests/unit/test_gemini_embedder.py`, `tests/unit/test_response_vector_store.py`
- **Next step:** [Step 3 — Uniqueness](STEP_03_UNIQUENESS.md)
