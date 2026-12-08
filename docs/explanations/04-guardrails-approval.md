# Part 4: Guardrails + approval

Date: 2026-12-07 (concept walkthrough — **Implemented** in `core/guardrails/`, `approval.py`, and `/responses` UI; GBP publishing is **Mock**).

## Two checks
1. **Review check (input)**: is the review legal / medical / financial / refund / abusive / has personal info? -> sets "needs approval" + reason.
2. **Reply check (output)**:
   - Rules (regex/keywords): phone, email, account numbers; "refund", "compensation", "we will fix"; internal words (e.g. "our CRM", "escalation team").
   - LLM judge: does the reply argue, invent facts, promise something, sound unprofessional?
   - Result: Guardrail Status = Passed / Flagged + reason.

## Example
Review (bank): "You charged me twice. Refund now or I'm going to consumer court!"
- Review check: financial + refund + legal -> needs approval.
- Bad draft: "Sorry! We will refund you within 24 hours." -> rule catches "refund... within 24 hours" (promise without authorization) -> regenerate.
- Good draft: "We're sorry for the trouble with the duplicate charge. Please contact our branch team so they can look into it for you."
- Guardrail Status: Flagged (legal + financial). Approval Status: Pending.

## Approval rule
- Pending: Negative, Mixed, any flag, low uniqueness.
- Auto-approve: only Positive + Passed + brand setting on (off by default).
- Human: Approve / Edit / Reject (via `/response/` API and React `/responses` approval screen).

## Status flow
Approval: Pending -> Approved / Rejected.
Publishing: Pending -> Published / Failed (+ Published Date / Error Details). Mock publisher for now.

## Interview line
"Guardrails run on both the review and the reply. Sensitive or flagged cases never auto-publish; they go to a human approval queue."
