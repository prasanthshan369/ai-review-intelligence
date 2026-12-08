"""Pure attempt-loop decisions for the Agent 4 graph: judge policy, final pick, final output."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from core.agents.response_generator.uniqueness import low_uniqueness_reason, pick_best
from core.guardrails import LOW_UNIQUENESS_REASON, decide_approval, evaluate_guardrails
from core.schemas import (
    ApprovalStatus,
    AttemptRecord,
    ResponseContext,
    ResponseOutput,
    RowStatus,
)


def should_run_judge(*, judge_enabled: bool, response_language: str) -> bool:
    """The judge runs when enabled, and ALWAYS for non-English replies: the regex rules are
    English-first (plus some Tamil/Hindi), so only the judge reads other languages' meaning."""
    language = response_language.strip().lower().split("-", 1)[0]
    return judge_enabled or language != "en"


def select_final_attempt(attempts: Sequence[AttemptRecord]) -> int:
    """Index of the attempt to keep: prefer attempts without fixable reply findings, then the
    lowest max_similarity / fewest generic phrases (`pick_best`), then the earliest."""
    if not attempts:
        raise ValueError("select_final_attempt needs at least one attempt")
    clean = [index for index, attempt in enumerate(attempts) if not attempt.reply_findings]
    candidates = clean or list(range(len(attempts)))
    best = pick_best([attempts[index].uniqueness for index in candidates])
    return candidates[best]


def build_final_output(
    context: ResponseContext,
    attempts: Sequence[AttemptRecord],
    *,
    final_index: int,
    response_id: UUID,
    default_auto_approve: bool,
    processing_date: datetime,
) -> ResponseOutput:
    """Turn the kept attempt into a Success `ResponseOutput` (guardrails + approval)."""
    final = attempts[final_index]
    outcome = evaluate_guardrails(
        context.review_findings, final.reply_findings, None, judge_error=final.judge_error
    )
    low_uniqueness = final.uniqueness.needs_regeneration
    decision = decide_approval(
        sentiment=context.sentiment,
        guardrail_outcome=outcome,
        low_uniqueness=low_uniqueness,
        brand_voice=context.brand_voice,
        default_auto_approve=default_auto_approve,
    )
    reasons = list(decision.reasons)
    if low_uniqueness:
        detail = low_uniqueness_reason(final.uniqueness, attempts=len(attempts))
        reasons = [detail if reason == LOW_UNIQUENESS_REASON else reason for reason in reasons]

    # PDF D "Approval Required / Reason for Manual Review": the model's own flag is ORed in.
    approval_required = decision.approval_required
    if final.reply.approval_required:
        approval_required = True
        reasons.append(f"Model requested manual review: {final.reply.manual_review_reason}")
    auto_approved = decision.auto_approved and not approval_required

    return ResponseOutput(
        review_id=context.review.review_id,
        business_name=context.review.business_name,
        review_sentiment=context.sentiment,
        status=RowStatus.Success,
        response_id=response_id,
        reply=final.reply,
        uniqueness=final.uniqueness.result,
        store_check_skipped=final.uniqueness.store_check_skipped,
        attempts=len(attempts),
        guardrail_status=outcome.status,
        guardrail_findings=outcome.findings,
        approval_required=approval_required,
        manual_review_reasons=reasons,
        approval_status=ApprovalStatus.Approved if auto_approved else ApprovalStatus.Pending,
        auto_approved=auto_approved,
        low_uniqueness=low_uniqueness,
        processing_date=processing_date,
    )
