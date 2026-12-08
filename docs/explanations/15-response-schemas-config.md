# 15 — Agent 4 Step 1: Response Schemas + Configuration

**Status:** Schemas and `RESPONSE_*` settings are **Implemented** (unit-tested and wired across Agent 4 graph, Excel writer, DB models, `/response/` API, and UI — see [21](21-response-graph-runner.md)–[23](23-response-approval-api.md)). *(Original Step 1 contract snapshot.)*

Agent naming: **Review Response Intelligence Agent (Agent 4)**, technical name `response`.

## Where things live
- `core/schemas/enums.py`: `GuardrailStatus`, `ApprovalStatus`, `PublishingStatus` and `GuardrailCategory` were added. Nothing existing changed.
- `core/schemas/response.py`: `BrandVoice`, `ResponseRequest`, `GeneratedReply`, `GuardrailFinding`, `LLMJudgeResult`, `UniquenessResult`, `ResponseOutput`.
- `core/config.py`: twelve `response_*` fields. Each env name is the upper-cased field name, for example `RESPONSE_SIMILARITY_THRESHOLD`.

## Data flow (contracts only)
```
ReviewInput (Agent 3 input) ─┐
Agent3Output (Agent 3 result) ├─> ResponseRequest ─> [Steps 2–7] ─> ResponseOutput
BrandVoice (brand guidelines) ┘        GeneratedReply (LLM), UniquenessResult (Qdrant),
                                       GuardrailFinding / LLMJudgeResult (guardrails)
```

## Which PDF rule each model covers
| Model | PDF source | What it enforces |
|---|---|---|
| `BrandVoice` | FR 10–11, §D "Brand Communication Guidelines", "Preferred Language" | Tone, guidelines, templates (style guidance only, never sent verbatim), vocabulary, phrases to avoid, preferred language (`None` = reply in the review's language) |
| `ResponseRequest` | FR 2, FR 4, FR 5 | Reuses `ReviewInput` + `Agent3Output` unchanged. `review_id` and `brand_name` must match. A Failed Agent 3 row is accepted here and failed later by the context node (decision M6). |
| `GeneratedReply` | §D OUTPUT list | `generated_response` (≤ 4096 chars), `response_language`, `contextual_relevance` 0–1, `approval_required`, plus `manual_review_reason` (required when approval is required) |
| `GuardrailFinding` / `LLMJudgeResult` | §C scenarios + additional rules | Typed `GuardrailCategory` and `source` = `rule` or `llm`. The judge's `passed` is true exactly when there are no findings. |
| `UniquenessResult` | §B.2–B.5, B.10 | Brand-level `max_similarity` and store-level `store_max_similarity` (decision M1), where store ≤ brand. `uniqueness_score = round(1 − max_similarity, 4)`. `is_unique` means `max_similarity <= threshold`. |
| `ResponseOutput` | Output Excel, FR 12, FR 14 | Carries all 11 PDF output columns, plus the status rules below |

## `ResponseOutput` rules
- **Success** requires a reply, a uniqueness result, a guardrail status and at least 1 attempt.
- **Failed** requires `error_details` and can't be approved or rejected.
- **Flagged** must come with findings, and findings must mean Flagged. A Flagged response must set `approval_required` (PDF §C: flag for manual approval).
- **`approval_required`** needs at least one entry in `manual_review_reasons`.
- **Published** requires Approved and `published_at`. `published_at` must stay empty otherwise.
- **Publishing Failed** requires Approved and `error_details`.

## PDF Output Excel → `ResponseOutput` (the writer comes in Step 8)
| Excel column | Field |
|---|---|
| Review ID | `review_id` |
| Business Name | `business_name` |
| Review Sentiment | `review_sentiment` (from Agent 3 `overall_sentiment`) |
| Generated Response | `reply.generated_response` |
| Response Uniqueness Score | `uniqueness.uniqueness_score` |
| Language | `reply.response_language` |
| Guardrail Status | `guardrail_status` |
| Approval Status | `approval_status` |
| Publishing Status | `publishing_status` (Pending / Published / Failed) |
| Published Date | `published_at` |
| Error Details | `error_details` |

## Settings
| Env | Default | Why |
|---|---|---|
| `RESPONSE_SIMILARITY_THRESHOLD` | 0.85 | PDF B.5/B.10: configurable. The value 0.85 is our choice; the PDF gives no number. |
| `RESPONSE_MAX_ATTEMPTS` | 3 | First try + 2 regenerations |
| `RESPONSE_AUTO_APPROVE_POSITIVE` | false | Human approval stays visible (FR 12) |
| `RESPONSE_LLM_JUDGE_ENABLED` | true | Turns the optional LLM guardrail layer on or off |
| `RESPONSE_CONCURRENCY` | 2 | Bulk generation (FR 15) |
| `RESPONSE_GENERATION_TEMPERATURE` | 0.7 | More varied wording than Agent 3's 0.2 (B.6) |
| `RESPONSE_EXAMPLES_TOP_K` | 3 | Approved "Previous Responses" put in the prompt (§D) |
| `RESPONSE_EMBEDDING_MODEL` / `_DIMENSIONS` | gemini-embedding-2 / 768 | Embedding model, and the vector size of the Qdrant collection |
| `RESPONSE_QDRANT_PATH` | data/qdrant | Local file mode. Tests use `:memory:`. The folder is git-ignored. |
| `RESPONSE_QDRANT_URL` | empty | When set, a Qdrant server is used instead of the path |
| `RESPONSE_QDRANT_COLLECTION` | responses | Collection name |

## Example
Review `R201` "Good Staff", 5★, ABC Cafe. Agent 3 found it Positive.
- `ResponseRequest(review, analysis, BrandVoice(brand_name="ABC Cafe"))` validates.
- Later steps would produce `ResponseOutput(status=Success, reply.generated_response="Our team will be delighted…", uniqueness.uniqueness_score=0.58, guardrail_status=Passed, approval_status=Pending, publishing_status=Pending)`.

## Interview line
"Agent 4's contracts reuse Agent 3's `ReviewInput` and `Agent3Output` unchanged and mirror the PDF's 11 output columns. Status invariants are enforced in Pydantic, so a Flagged reply can't skip approval and an unapproved reply can't be marked Published."
