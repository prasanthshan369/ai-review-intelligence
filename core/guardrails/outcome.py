"""Combine guardrail findings and decide approval (pure; PDF Agent 4 section C and FR 12)."""

from collections.abc import Sequence

from core.schemas import (
    ApprovalDecision,
    BrandVoice,
    GuardrailCategory,
    GuardrailFinding,
    GuardrailOutcome,
    GuardrailStatus,
    LLMJudgeResult,
    Sentiment,
)

# These describe the customer's complaint, not the reply, so rewriting cannot clear them.
REVIEW_ONLY_CATEGORIES = frozenset(
    {
        GuardrailCategory.LegalComplaint,
        GuardrailCategory.MedicalComplaint,
        GuardrailCategory.FinancialComplaint,
    }
)

# Generic decide_approval reason; the graph replaces it with the detailed low_uniqueness_reason.
LOW_UNIQUENESS_REASON = "Low uniqueness after maximum regeneration attempts"

# Regeneration instructions per fixable category.
_FEEDBACK: dict[GuardrailCategory, str] = {
    GuardrailCategory.RefundOrCompensationPromise: (
        "remove the refund or compensation promise; invite the customer to contact the team "
        "instead"
    ),
    GuardrailCategory.UnauthorizedCommitment: (
        "do not commit to fixes, guarantees or timelines"
    ),
    GuardrailCategory.PersonalInformation: (
        "do not include phone numbers, email addresses, account or ID numbers"
    ),
    GuardrailCategory.ConfidentialInformation: (
        "do not reveal confidential customer or business information"
    ),
    GuardrailCategory.InternalProcess: (
        "do not mention internal systems, tickets, teams or policies"
    ),
    GuardrailCategory.MisleadingPromotion: (
        "remove promotional claims such as 'best in town', '#1' or '100%'"
    ),
    GuardrailCategory.Argumentative: (
        "do not argue with or blame the customer; acknowledge their experience"
    ),
    GuardrailCategory.AbusiveLanguage: "keep the language professional and polite",
    GuardrailCategory.UnsupportedClaim: "do not state facts or details that are not in the review",
    GuardrailCategory.UnexpectedScript: (
        "write the whole reply in the script of the reply language; do not mix in letters "
        "from other scripts"
    ),
}


def _dedupe(findings: Sequence[GuardrailFinding]) -> list[GuardrailFinding]:
    """Keep the first finding per (source, category)."""
    seen: set[tuple[str, GuardrailCategory]] = set()
    unique: list[GuardrailFinding] = []
    for finding in findings:
        key = (finding.source, finding.category)
        if key not in seen:
            seen.add(key)
            unique.append(finding)
    return unique


def _reason(finding: GuardrailFinding) -> str:
    return f"{finding.category.value}: {finding.reason}"


def evaluate_guardrails(
    review_findings: Sequence[GuardrailFinding],
    reply_findings: Sequence[GuardrailFinding],
    judge_result: LLMJudgeResult | None,
    *,
    judge_error: str | None,
) -> GuardrailOutcome:
    """Merge review rules, reply rules and the judge into one outcome.

    `judge_result=None, judge_error=None` means the judge is disabled (rules only).
    `judge_error` set means the judge was enabled but failed: the response is never passed
    silently, it goes to human approval with the error type as the reason.
    """
    if judge_result is not None and judge_error is not None:
        raise ValueError("pass either judge_result or judge_error, not both")

    judge_findings = judge_result.findings if judge_result else []
    findings = _dedupe([*review_findings, *reply_findings, *judge_findings])
    reply_side = _dedupe([*reply_findings, *judge_findings])
    fixable = [f for f in reply_side if f.category not in REVIEW_ONLY_CATEGORIES]

    reasons = [_reason(finding) for finding in findings]
    if judge_error is not None:
        reasons.append(f"LLM guardrail judge unavailable: {judge_error}")

    return GuardrailOutcome(
        status=GuardrailStatus.Flagged if findings else GuardrailStatus.Passed,
        findings=findings,
        approval_required=bool(reasons),
        manual_review_reasons=reasons,
        fixable_findings=fixable,
    )


def build_guardrail_feedback(fixable_findings: Sequence[GuardrailFinding]) -> str:
    """Regeneration instructions for the Step 6 prompt; empty when nothing is fixable."""
    instructions: list[str] = []
    for finding in fixable_findings:
        instruction = _FEEDBACK.get(finding.category)
        if instruction and instruction not in instructions:
            instructions.append(instruction)
    if not instructions:
        return ""
    text = "; ".join(instructions)
    return f"{text[0].upper()}{text[1:]}."


def decide_approval(
    *,
    sentiment: Sentiment,
    guardrail_outcome: GuardrailOutcome,
    low_uniqueness: bool,
    brand_voice: BrandVoice,
    default_auto_approve: bool,
) -> ApprovalDecision:
    """PDF FR 12: human approval before publishing, especially negative or sensitive reviews.

    Auto-approve only Positive + Passed + unique enough + brand/global auto-approve on.
    Everything else waits as Pending (Neutral included).
    """
    reasons: list[str] = []
    if sentiment in (Sentiment.Negative, Sentiment.Mixed):
        reasons.append(f"{sentiment.value} review requires human approval")
    if guardrail_outcome.approval_required:
        reasons.extend(guardrail_outcome.manual_review_reasons)
    if low_uniqueness:
        reasons.append(LOW_UNIQUENESS_REASON)
    if reasons:
        return ApprovalDecision(approval_required=True, auto_approved=False, reasons=reasons)

    auto_approved = (
        sentiment == Sentiment.Positive
        and guardrail_outcome.status == GuardrailStatus.Passed
        and brand_voice.resolve_auto_approve_positive(default_auto_approve)
    )
    return ApprovalDecision(approval_required=False, auto_approved=auto_approved)
