# Implementation Documentation Index

This folder contains engineering implementation documentation for both assessment agents alongside the ProManage PDF compliance audit.

- **Concept walkthroughs** live in [docs/explanations/](../explanations/01-big-picture.md) (beginner-friendly explanations and diagrams).
- **PDF compliance matrices** live in [Agent 3 Requirements Coverage](../review-intelligence-requirements-coverage.md), [Agent 4 Requirements Coverage](../response-requirements-coverage.md), and [COMPLIANCE_AUDIT.md](COMPLIANCE_AUDIT.md).
- **Demo guides** live in [5-Minute Agent 3 Demo](../demo-review-intelligence.md), [5-Minute Agent 4 Demo](../demo-response-intelligence.md), and [Frontend Manual Demo Checklist](../frontend-demo-checklist.md).

---

## Status Conventions

| Label | Meaning |
|---|---|
| `Implemented` | Code and offline unit/integration checks exist and were verified locally |
| `Mock` | Working local stand-in (no external network call or real Google GBP traffic) |
| `Partial` | Core behaviour implemented with documented scope limits or unverified variants |
| `Not live-tested` | Code/tests exist, but have not been exercised against the live target model/service |
| `Pending` | Planned/designed interface seam, awaiting external access or future scope |

---

## Agent 3 — Review Sentiment & Attribute Intelligence (`core/agents/review_intelligence/`)

Organized into six logical implementation steps matching the codebase:

| Step | Scope | Key Modules |
|---|---|---|
| [01 — Schemas, Config & Ingestion](agent3/STEP_01_SCHEMAS_CONFIG_INGESTION.md) | `REVIEW_INTELLIGENCE_*` settings, Pydantic contracts, Excel reader, Mock GBP import channel, samples | `core/config.py`, `core/schemas/`, `core/excel/reader.py`, `core/gbp/review_source.py`, `scripts/` |
| [02 — Taxonomy, LLM & Analysis Nodes](agent3/STEP_02_TAXONOMY_PROMPTS_NODES.md) | 5 category defaults (44 attrs), 25 aliases, brand custom catalog, Gemini/Fake LLM clients, Node 1 & Node 2 | `core/attributes/`, `core/llm/`, `core/agents/review_intelligence/{prompts,nodes}/` |
| [03 — Evidence Validation & LangGraph](agent3/STEP_03_EVIDENCE_VALIDATION_GRAPH.md) | Verbatim normalized substring check, bounded correction retries, drop-not-fail, 3-node StateGraph & runner | `core/validation/evidence.py`, `nodes/evidence_check.py`, `graph.py`, `runner.py` |
| [04 — Batch Runner, Aggregation & Excel CLI](agent3/STEP_04_BATCH_AGGREGATION_EXCEL_CLI.md) | Bounded async batch runner, frequency importance, recurring themes, A.6 not-mentioned helper, 2-sheet Excel & CLI | `batch.py`, `core/aggregation/`, `core/excel/writer.py`, `scripts/run_review_intelligence_excel.py` |
| [05 — PostgreSQL Persistence & FastAPI](agent3/STEP_05_PERSISTENCE_AND_API.md) | Migration `0001_initial_schema`, repositories, `/review-intelligence/` & `/brands/` APIs, hidden `/agent3/` alias | `api/`, `migrations/versions/0001_initial_schema.py` |
| [06 — Frontend Analysis UI](agent3/STEP_06_FRONTEND_ANALYSIS_UI.md) | Upload & `?job=` polling, KPIs & Recharts, searchable review table, `<mark>` evidence drawer, Brand Settings | `web/src/app/`, `web/src/features/{upload,jobs,results,brands}/` |

---

## Agent 4 — Review Response Intelligence (`core/agents/response_generator/`)

Organized into eleven backend steps and six frontend UI steps:

| Step | Scope | Document |
|---|---|---|
| Step 1 | Response contracts & `RESPONSE_*` config | [STEP_01_SCHEMAS_CONFIG.md](agent4/STEP_01_SCHEMAS_CONFIG.md) |
| Step 2 | `GeminiEmbedder`, `FakeEmbedder` (`Mock`), `ResponseVectorStore` (Qdrant) | [STEP_02_EMBEDDER_QDRANT.md](agent4/STEP_02_EMBEDDER_QDRANT.md) |
| Step 3 | Brand/store/batch uniqueness checker, generic phrases, feedback | [STEP_03_UNIQUENESS.md](agent4/STEP_03_UNIQUENESS.md) |
| Step 4 | Review & reply regex guardrails, Tamil/Hindi rules, script check, LLM judge | [STEP_04_GUARDRAILS.md](agent4/STEP_04_GUARDRAILS.md) |
| Step 5 | Context packet builder, Agent 3 reuse, Unicode/English language hint | [STEP_05_CONTEXT.md](agent4/STEP_05_CONTEXT.md) |
| Step 6 | PDF §D reply generation prompt, conditional rules, judge review-only fix | [STEP_06_GENERATION.md](agent4/STEP_06_GENERATION.md) |
| Step 7 | LangGraph generate/evaluate loop, same-brand sequential bulk runner | [STEP_07_GRAPH_RUNNER.md](agent4/STEP_07_GRAPH_RUNNER.md) |
| Step 8 | 11-column Excel writer + Notes sheet, brand voice JSON, Agent 3 → 4 CLI | [STEP_08_EXCEL_CLI.md](agent4/STEP_08_EXCEL_CLI.md) |
| Step 9 | Migration `0002_agent4_responses`, approval transitions, Qdrant sync, Mock GBP publisher | [STEP_09_APPROVAL_DB_PUBLISH.md](agent4/STEP_09_APPROVAL_DB_PUBLISH.md) |
| Step 10 | FastAPI `/response/` endpoints & runtime lifecycle | [STEP_10_API_ROUTES.md](agent4/STEP_10_API_ROUTES.md) |
| Step 11 | PDF coverage verification & live check summary | [STEP_11_COVERAGE_LIVE.md](agent4/STEP_11_COVERAGE_LIVE.md) |
| Frontend F0 | Route naming migration (`reviewIntelligence.ts`), `responses.ts` API client | [FRONTEND_00_NAMING_API.md](agent4/FRONTEND_00_NAMING_API.md) |
| Frontend F1 | Agent 4 dashboard summary tiles & approval queue (`/responses`) | [FRONTEND_01_DASHBOARD_QUEUE.md](agent4/FRONTEND_01_DASHBOARD_QUEUE.md) |
| Frontend F2–F3 | Response detail drawer & approve/edit+re-check/reject/publish actions | [FRONTEND_02_03_DRAWER_ACTIONS.md](agent4/FRONTEND_02_03_DRAWER_ACTIONS.md) |
| Frontend F4 | Publishing history (Mock) tab & demo banner | [FRONTEND_04_PUBLISHING_HISTORY.md](agent4/FRONTEND_04_PUBLISHING_HISTORY.md) |
| Frontend F5 | Navigation polish, How-It-Works card, sample download, drawer guidance | [FRONTEND_05_UI_POLISH.md](agent4/FRONTEND_05_UI_POLISH.md) |

