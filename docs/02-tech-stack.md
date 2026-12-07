# Tech stack: Agent 3 + Agent 4 (Step 5)

Date: 2026-12-07. Stack decision only. Architecture is Step 6. No code yet.
Reference: JD tech list (working reference, original JD unavailable) + assessment PDF + ProManage mapping (promanage-agent3-4-mapping.md).
Rule: pick only what the assessment needs. Every item says why and how.

## Selected

| Area | Choice | Why | How it's used |
|---|---|---|---|
| Language + API | Python 3.12 + FastAPI | JD lists both. PDF needs input "through Excel, API". Python has the best AI + Excel libraries. | REST endpoints: upload Excel, analyze reviews (Agent 3), generate replies (Agent 4), approve/reject, publish. Swagger UI comes free for demo. |
| LLM | Google Gemini, `gemini-3.8-flash` (GA Sep 2026); `gemini-3.5-flash-lite` as cheaper bulk option | JD lists Gemini. Supports JSON schema output (PDF asks "valid structured JSON"). Strong multilingual (Tamil, Hindi). Same provider as OnusSync. | Agent 3: review-level + attribute-level analysis. Agent 4: reply generation + LLM guardrail check. Called through a small provider interface, so GPT/Claude can be swapped in. |
| Structured output | Pydantic models + Gemini JSON schema mode | PDF fixes JSON fields and Excel columns. Validation stops broken LLM output. | Schemas for ReviewAnalysis, AttributeSentiment, GeneratedResponse. Invalid output -> retry, then mark row Failed. |
| Embeddings | `gemini-embedding-2` (GA Apr 2026) | PDF: "semantic similarity or embedding-based comparison". Same API key as the LLM, multilingual. | Embed every generated reply. Used for the uniqueness check. |
| Vector DB | Qdrant (Docker) | JD lists it. PDF recommends "vector database". Payload filters fit store-level + brand-level checks exactly. Already in OnusSync. | Collection `responses` with payload `store_id`, `brand_id`, `language`. Search same store, then same brand. Similarity > configurable threshold -> regenerate. Uniqueness Score = 1 - max similarity. |
| Agent orchestration | LangGraph | JD lists it. Agent 4 is a real graph: generate -> similarity check -> loop back to regenerate -> guardrails -> branch to approval or auto-approve. Has human-in-the-loop support. | Agent 4: graph with a regenerate loop (max N tries) and an approval branch. Agent 3: small 2-node graph (review-level -> attribute-level) as the PDF asks for "two-level analysis". |
| Database | PostgreSQL (Docker) + SQLAlchemy | JD lists it. PDF needs response history and Approval / Publishing status tracking. Relational fits brands -> stores -> reviews -> responses. | Tables: brands (tone, instructions, templates, custom attributes), stores, reviews, analyses, responses (status fields, published date, error). |
| Excel I/O | pandas + openpyxl | PDF input and output are Excel, with fixed columns and 2 sheets for Agent 3. | Read input Excel. Write Agent 3 (Review Summary + Attribute-Level Sentiment) and Agent 4 output sheets. |
| Guardrails | Own 2-layer check: rules (regex/keywords) + LLM classifier | PDF lists exact scenarios (refund, legal, medical/financial, abusive, PII, internal process). A library adds weight without matching these rules. | Rules catch PII patterns, refund/compensation promises, legal/medical/financial keywords. LLM check reviews the draft reply against the PDF rules. Output: Guardrail Status Passed/Flagged + reason. Flagged -> Approval Pending. |
| GBP publishing | Publisher interface + MockPublisher | PDF: publish "wherever API permissions allow". We don't have GBP API access. | Mock sets Publishing Status + Published Date. Real GBP adapter (OAuth2 + reviews reply API) documented as next step, not claimed as built. |
| Tracing + eval | LangSmith (optional via env var) + pytest with a small labelled review set | JD lists LangSmith, tracing, evaluation. Shows the LLM steps are measured, not guessed. | Traces each graph run. Tests: schema validity, sentiment/attribute accuracy on labelled reviews, uniqueness on the PDF's "Good / Excellent / Good Staff" case, guardrail cases. |
| Frontend | React + TypeScript + Vite (minimal) | JD lists React/TS. Human approval is easier to demo with a screen. User's strongest skill. | 3 screens: upload Excel, results table, approval queue (approve/edit/reject). Built last. If time is short, Swagger UI is the fallback. |
| Packaging | Docker Compose + Git + GitHub Actions (lint + tests) | JD lists Docker, CI/CD, Git. Reviewer can start everything with one command. | Services: api, postgres, qdrant (frontend optional). CI runs pytest on push. |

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
