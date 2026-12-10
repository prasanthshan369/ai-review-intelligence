# Tech stack: Agent 3 + Agent 4

Date: 2026-12-07 (initial selection). Updated with actual implementation notes.
Reference: JD tech list + "Automation Agent Requirements – GBP" assessment specification + ProManage mapping ([01-promanage-research-mapping.md](01-promanage-research-mapping.md)). For actual implemented layout and modules, see [03-architecture.md](03-architecture.md) and [submission/PROJECT_TECHNICAL_DOCUMENTATION.md](submission/PROJECT_TECHNICAL_DOCUMENTATION.md).

## Selected

| Area | Choice | Why | How it's used |
|---|---|---|---|
| Language + API | Python 3.11+ + FastAPI | Assessment needs input "through Excel, API" and Python has the best AI + Excel libraries (`Python 3.11.14` in `.venv`, `pyproject.toml` targets `py311`). | REST endpoints: upload Excel, analyze reviews (`/review-intelligence/`), generate & approve replies (`/response/`), publish (Mock). Swagger UI at `/docs`. |
| LLM | Google Gemini, `gemini-3.8-flash` (GA Sep 2026); `gemini-3.5-flash-lite` as cheaper bulk option | JD lists Gemini. Supports JSON schema output (PDF asks "valid structured JSON"). Strong multilingual (Tamil, Hindi). Same provider as OnusSync. | Agent 3: review-level + attribute-level analysis. Agent 4: reply generation + LLM guardrail check. Called through a small provider interface, so GPT/Claude can be swapped in. |
| Structured output | Pydantic models + Gemini JSON schema mode | PDF fixes JSON fields and Excel columns. Validation stops broken LLM output. | Schemas for ReviewAnalysis, AttributeSentiment, GeneratedResponse. Invalid output -> retry, then mark row Failed. |
| Embeddings | `gemini-embedding-2` (GA Apr 2026) | PDF: "semantic similarity or embedding-based comparison". Same API key as the LLM, multilingual. | Embed every generated reply. Used for the uniqueness check. |
| Vector DB | Qdrant (`data/qdrant` local file default, `:memory:` in tests, or optional server via `RESPONSE_QDRANT_URL`) | Payload filters fit store-level + brand-level uniqueness checks cleanly (`responses` collection). Note: `docker-compose.yml` defines `postgres` only; server-mode Qdrant runs externally when `RESPONSE_QDRANT_URL` is configured. | Collection `responses` with payload `brand_name`, `gbp_location_id`, `review_id`, `approval_status`, `generated_response`, `response_language`. Similarity > configurable threshold -> regenerate. Uniqueness Score = 1 - max similarity. |
| Agent orchestration | LangGraph | Agent 3 runs a 3-node workflow (`review_level -> attribute_level -> evidence_check`); Agent 4 runs a generate/evaluate loop (`context -> generate -> evaluate -> generate | finalize`) with bounded retries and human approval state. | Agent 3 (`core/agents/review_intelligence/graph.py`); Agent 4 (`core/agents/response_generator/graph.py`). |
| Database | PostgreSQL (`docker-compose.yml` or local) + SQLAlchemy 2.x + Alembic | Assessment needs persistent job history, extracted attributes, and response Approval / Publishing status tracking. | Migrations `0001_initial_schema` (`brands`, `stores`, `brand_attributes`, `jobs`, `reviews`, `review_analyses`, `attribute_sentiments`) and `0002_agent4_responses` (`brand_voices`, `responses`). |
| Excel I/O | openpyxl | PDF input and output are `.xlsx` with fixed columns (`core/excel/`). | Read input Excel (`reader.py`). Write Agent 3 (`writer.py`) and Agent 4 (`response_writer.py`) workbooks with formula-safe literal string cells (`cell.data_type = "s"`). |
| Guardrails | Own 2-layer check: rules (regex/keywords) + LLM classifier | PDF lists exact scenarios (refund, legal, medical/financial, abusive, PII, internal process). A library adds weight without matching these rules. | Rules catch PII patterns, refund/compensation promises, legal/medical/financial keywords. LLM check reviews the draft reply against the PDF rules. Output: Guardrail Status Passed/Flagged + reason. Flagged -> Approval Pending. |
| GBP I/O | `ReviewSource` + `MockGBPReviewSource`, `Publisher` + `MockGBPPublisher` (**Mock**) | PDF asks for GBP ingestion and reply "wherever API permissions allow". No real GBP API access exists yet. | Mock JSON fixture (`data/samples/mock_gbp_reviews.json`) + Mock publisher setting status/date/reply ID; real GBP OAuth2 adapters documented as Pending. |
| Testing + fake mode | Pytest + Fake LLM / Fake Embedder (`Mock`) | Deterministic offline verification without spending live Gemini quota. | Unit + DB (`@pytest.mark.db`) + optional live (`@pytest.mark.live`) suites; `LLM_MODE=fake` and `RESPONSE_EMBEDDING_PROVIDER=fake` for offline UI/dev runs. |
| Frontend | React 19 + TypeScript + Vite + Tailwind v4 + TanStack Query/Table + Recharts | Interactive approval workflow, highlighted evidence inspection, and brand attribute management. | Routes: `/` (`UploadPage`), `/results/:jobId` (`ResultsPage`), `/responses` (`ResponsesPage` queue & publishing history), `/brands` (`BrandSettingsPage`). |
| Packaging | Docker Compose (`postgres`) | Local reproducible PostgreSQL with automatic test DB creation (`scripts/postgres-init/`). | Run `docker compose up -d` for Postgres (`api`, `web`, and optional Qdrant run natively via `.venv` / `npm run dev` / external Qdrant URL). |

## Left out (and why)

| Item | Reason |
|---|---|
| LangChain (chains) | LangGraph + the Gemini SDK are enough. Extra abstraction would hide the prompts the reviewer wants to see. |
| CrewAI, AutoGen | Both agents are fixed, step-by-step workflows, not multi-agent conversations. |
| Pinecone, Weaviate, Chroma | One vector DB is enough. Qdrant: JD + local Docker + payload filters + already in OnusSync. |
| MySQL, MongoDB | PostgreSQL covers it. |
| Redis | Bulk jobs for the assessment's data size can run with FastAPI background tasks. Redis queue noted as a scale-up step. |
| Node.js/Express, Django, .NET | One backend (FastAPI) is enough. OnusSync (Node) can call it over REST later. |
| Kubernetes | Docker Compose is enough for a 2-3 day prototype. |
| Webhooks, real OAuth2 | Only needed for live GBP integration, which we can't access. Documented as future step. |
| MCP, Function/Tool calling | Structured JSON output fits better. No tools are needed for the model to call. |
| Full RAG | Not needed. The only retrieval is fetching similar past replies for the uniqueness check (and passing a few as "Previous Responses" in the prompt, as the PDF suggests). |
| GPT, Claude | Not used, but the provider interface keeps them swappable. |

## Reuse note (internal only)
Agent logic lives in a plain Python package (no FastAPI imports), with interfaces for LLM, vector store and publisher. That keeps it clean for the assessment and easy to call from OnusSync later. No extra scope.

Sources: Gemini model IDs from https://ai.google.dev/gemini-api/docs/changelog (checked 2026-12-07); LangGraph v1 https://blog.langchain.com/langchain-langgraph-1dot0
