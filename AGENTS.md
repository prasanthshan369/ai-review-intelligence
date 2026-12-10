# AGENTS.md — Engineering Standards

## Source of Truth
- Follow the ProManage assessment PDF and `docs/01-promanage-research-mapping.md`, `docs/02-tech-stack.md`, `docs/03-architecture.md`. Do not invent requirements.

## Code Quality
- Python 3.11+, Pydantic v2, full type hints, `mypy --strict` clean, `ruff check .` clean.
- Use clear names and small, single-purpose functions; avoid overengineering and duplicate logic.
- Comment only non-obvious business rules, design decisions, retries/fallbacks, guardrails, thresholds, external API limits, and edge cases. Never write comments that repeat code or leave `TODO` noise.

## Production & Architecture
- Validate all external inputs; raise explicit, typed exceptions and never swallow errors.
- Never log API keys, secrets, or PII.
- Keep all business and agent logic in `core/` (zero FastAPI imports); keep API routes thin.
- Use `async` where I/O benefits (LLM calls, network/DB I/O).

## Honesty & Status Labeling
- Label every feature accurately as `Implemented`, `Mock`, `Pending`, or `Not live-tested`.
- Never claim real GBP publishing or live Gemini/Qdrant verification unless actually executed and observed.

## Testing & Checks (Every Step)
- Add unit tests (plus integration tests where useful) covering success, failure, and edge cases. Never weaken or edit tests merely to pass.
- Mark live external API tests with `@pytest.mark.live`.
- Run before reporting: `pytest -q`, `mypy core`, and `ruff check .`.

## Git Hygiene
- Never commit `.env`, secrets/keys, caches, or generated output files; keep only placeholders in `.env.example`.
- Never run `git commit` or `git push`; the user owns all Git operations.

## Workflow
1. Inspect relevant docs and existing code.
2. Implement only the requested scope.
3. Add/update tests and docs.
4. Run checks (`pytest -q`, `mypy core`, `ruff check .`).
5. Self-review for complexity, duplication, and leakage.
6. Report using the template below, then stop and wait.

## Step Report Template
1. **What**: Concise summary of what was built.
2. **Why**: Requirement/architecture rationale.
3. **Files changed**: Exact modified and created paths.
4. **Real example**: Concrete domain input/output example.
5. **Key logic / decisions**: Non-obvious rules, constraints, or trade-offs.
6. **Tests + results**: Tests added and exact `pytest -q` output.
7. **Ruff / mypy results**: Exact `ruff check .` and `mypy core` outputs.
8. **Limitations / pending**: Mocked parts, unverified live calls, or gaps.
9. **Next step**: Recommended next step (not started).
10. **Interview explanation**: 3–4 line summary ready for technical discussion.

## Naming
Use these names consistently. "Agent 3" / "Agent 4" refer to the assessment PDF numbering only.

| | PDF Agent 3 | PDF Agent 4 |
| --- | --- | --- |
| Display name | Review Sentiment & Attribute Intelligence Agent | Review Response Intelligence Agent |
| Technical name | `review_intelligence` | `response` |
| Configuration prefix | `REVIEW_INTELLIGENCE_` | `RESPONSE_` |
| API route prefix | `/review-intelligence/` | `/response/` |
| Code folder | `core/agents/review_intelligence/` | `core/agents/response_generator/` |
| Status | Implemented | Implemented (Steps 1–11 + frontend approvals; GBP publishing Mock) |

- Agent 3 legacy compatibility: `/agent3/...` routes remain a deprecated alias hidden from OpenAPI, and `AGENT3_CONCURRENCY` is still read as a fallback for `REVIEW_INTELLIGENCE_CONCURRENCY`. Do not add new `agent3` identifiers.
- Frozen contracts, never renamed: the persisted `jobs.type` values (`"agent3"`, and `"response"` for Agent 4), DB tables and columns, Alembic revisions, Excel sheet names and Excel output column names.

## Module Responsibilities
| Folder | Responsibility |
| --- | --- |
| `core/config.py` | Settings from env |
| `core/schemas/` | Pydantic input/output contracts |
| `core/llm/` | Gemini client, errors, `StructuredLLM` protocol |
| `core/attributes/` | Category defaults, aliases, brand custom attributes |
| `core/agents/review_intelligence/prompts/` | Prompt text only |
| `core/agents/review_intelligence/nodes/` | One workflow operation per file |
| `core/agents/review_intelligence/` (`graph`, `runner`, `batch`) | Orchestration |
| `core/embeddings/` | `Embedder` protocol, `GeminiEmbedder`, `FakeEmbedder` (Mock), `build_embedder` factory |
| `core/agents/response_generator/` (`vector_store.py`, `uniqueness.py`) | Agent 4: Qdrant response history; uniqueness engine (brand/store/batch similarity, generic phrases) |
| `core/agents/response_generator/prompts/`, `nodes/` | Agent 4 prompt text only; one operation per node file (context, reply generation, guardrail judge) |
| `core/agents/response_generator/` (`graph`, `attempts`, `runner`, `batch`, `dependencies`) | Agent 4 orchestration: attempt loop, final pick/approval, bulk runner, dependency factory |
| `core/agents/response_generator/feedback.py` | Agent 4 combined regeneration feedback (uniqueness + guardrails) |
| `core/agents/response_generator/language.py` | Agent 4 advisory reply-language hint (Unicode script + English stopwords) |
| `core/agents/response_generator/` (`brand_config.py`, `pipeline.py`) | Agent 4 brand voice JSON loader; Agent 3 → Agent 4 pipeline (CLI) |
| `core/agents/response_generator/approval.py` | Agent 4 approval workflow: pure transitions + `ResponseApprovalActions` (Qdrant sync, edit re-check, publish) |
| `core/publishing/` | `Publisher` protocol and `MockGBPPublisher` (Mock) |
| `core/gbp/` | `ReviewSource` protocol, `MockGBPReviewSource` (Mock), GBP review → `ReviewInput` mapping |
| `core/guardrails/` | Agent 4 guardrail rules (pure regex/keywords) and outcome/approval decisions |
| `core/validation/` | Pure checks (evidence, Unicode scripts) |
| `core/aggregation/` | Pure batch calculations (importance, recurring, not-mentioned attributes) |
| `core/excel/` | Excel read/write (`writer.py` Agent 3, `response_writer.py` Agent 4, shared `sheets.py`) |
| `api/` | FastAPI + DB (later steps) |
| `web/` | React + TypeScript + Vite frontend (`app/`, `features/`, `shared/`) |
| `tests/unit`, `tests/integration` | Module tests / component + live + db tests |
| `docs/` | Architecture and explanations |

Do not rename existing folders. Add a shared helper module only when code is really reused.

## AI Engineering
- Prompts live in `prompts/`, never inside node logic.
- LLM calls only in nodes; validation, aggregation, Excel stay pure Python.
- Every LLM caller depends on `StructuredLLM` so tests use fakes.

## Frontend (web/)
- **Stack**: React + TypeScript + Vite, Tailwind v4, Axios, React Router, TanStack Query (server state + job polling via `refetchInterval`), TanStack Table, Recharts, Lucide. No Redux, no WebSocket, no auth.
- **Structure (`web/src/`)**: `app/` (router, layout, providers), `features/<name>/` (`upload`, `jobs`, `results`, `brands`, `approvals` — each owning its components + hooks), `shared/` (API client, UI, types, utils). Create folders only when a step needs them.
- **Rules**: Generate API types from FastAPI OpenAPI (`openapi-typescript`) — never hand-write them; route all HTTP through `shared/api`; keep server data in TanStack Query; handle backend errors (`404`, `409` job not finished, `413`, `415`, `422`) with readable messages; use semantic theme tokens and `shared/ui` primitives (`Card`, `Button`, `Badge`) with no raw palette classes (`bg-white`, `text-gray-*`, `bg-blue-*`); label UI features `Implemented`/`Mock`/`Pending`/`Not live-tested`.
- **Checks**: Run `npm run lint`, `npm run typecheck`, `npm run build`, and `npm test` on every frontend step.

## Code Review Checklist (before reporting)
Necessary? Readable? Right module? Duplicated logic? Deep nesting? Exceptions explicit? Types/schemas correct? Testable alone?

## Human Ownership
The developer must be able to read, explain, modify and debug every module. Each step documents its real execution flow in `docs/explanations/`.
