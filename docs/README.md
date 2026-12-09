# Documentation Index

Read in this order if you are reviewing the project for the first time.

| I want to… | Read |
| --- | --- |
| Understand the whole system in 5 minutes | [Root README](../README.md) (see "Agent 3 → Agent 4 → Human Approval") and [explanations/01-big-picture.md](explanations/01-big-picture.md) |
| See how each PDF requirement is covered | [submission/REQUIREMENT_COVERAGE.md](submission/REQUIREMENT_COVERAGE.md) |
| Read the assessment report | [submission/PROJECT_ASSESSMENT_REPORT.md](submission/PROJECT_ASSESSMENT_REPORT.md) and [submission/PROJECT_TECHNICAL_DOCUMENTATION.md](submission/PROJECT_TECHNICAL_DOCUMENTATION.md) |
| Understand the architecture and tech choices | [03-architecture.md](03-architecture.md), [02-tech-stack.md](02-tech-stack.md), [01-promanage-research-mapping.md](01-promanage-research-mapping.md) |
| Follow Agent 3 (review intelligence) step by step | [explanations/02-agent3-flow.md](explanations/02-agent3-flow.md), then 08–14 |
| Follow Agent 4 (replies) and human approval | [explanations/03-agent4-flow.md](explanations/03-agent4-flow.md), [explanations/04-guardrails-approval.md](explanations/04-guardrails-approval.md), then 15–24 |
| Understand the frontend | `explanations/frontend-*.md` and [../web/README.md](../web/README.md) |
| Run a demo | [demo-review-intelligence.md](demo-review-intelligence.md), [demo-response-intelligence.md](demo-response-intelligence.md), [frontend-demo-checklist.md](frontend-demo-checklist.md) |
| Deploy | [deployment.md](deployment.md) |
| See the build history and PDF audit | [implementation/README.md](implementation/README.md), [implementation/COMPLIANCE_AUDIT.md](implementation/COMPLIANCE_AUDIT.md) |
| Prepare for the interview | [prep/DEMO_SCRIPT.md](prep/DEMO_SCRIPT.md), [prep/INTERVIEW_QA.md](prep/INTERVIEW_QA.md) |
| Read the original assessment | [reference/assessment.pdf](reference/assessment.pdf) |

## Folder guide

- `explanations/`: plain-language walkthroughs of how the code runs (numbered by topic; some numbers are unused).
- `implementation/`: step-by-step build notes for Agent 3 and Agent 4.
- `submission/`: final report, technical documentation and requirement coverage for ProManage.
- `prep/`: demo script and interview Q&A.
- `reference/`: the assessment PDF (source of truth).
- Top-level `*-requirements-coverage.md`: per-agent coverage notes kept from development; `submission/REQUIREMENT_COVERAGE.md` is the combined, final version.
