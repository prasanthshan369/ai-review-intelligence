import pytest

from core.guardrails import build_guardrail_feedback, decide_approval, evaluate_guardrails
from core.schemas import (
    BrandVoice,
    GuardrailCategory,
    GuardrailFinding,
    GuardrailOutcome,
    GuardrailStatus,
    LLMJudgeResult,
    Sentiment,
)

C = GuardrailCategory
VOICE = BrandVoice(brand_name="ABC Cafe")


def _rule(category: C, reason: str = "matched") -> GuardrailFinding:
    return GuardrailFinding(source="rule", category=category, reason=reason)


def _llm(category: C, reason: str = "judged") -> GuardrailFinding:
    return GuardrailFinding(source="llm", category=category, reason=reason)


PASSED = evaluate_guardrails([], [], LLMJudgeResult(passed=True), judge_error=None)


# --- evaluate_guardrails ------------------------------------------------------------


def test_no_findings_is_passed_without_approval() -> None:
    assert PASSED.status == GuardrailStatus.Passed
    assert PASSED.approval_required is False
    assert PASSED.manual_review_reasons == []
    assert PASSED.fixable_findings == []


def test_judge_disabled_rules_only_still_passes() -> None:
    outcome = evaluate_guardrails([], [], None, judge_error=None)
    assert outcome.status == GuardrailStatus.Passed
    assert outcome.approval_required is False


def test_any_finding_flags_and_requires_approval_with_readable_reason() -> None:
    outcome = evaluate_guardrails(
        [_rule(C.LegalComplaint, "review mentions 'consumer court'")], [], None, judge_error=None
    )
    assert outcome.status == GuardrailStatus.Flagged
    assert outcome.approval_required is True
    assert outcome.manual_review_reasons == ["Legal Complaint: review mentions 'consumer court'"]


def test_findings_are_deduplicated_by_source_and_category() -> None:
    outcome = evaluate_guardrails(
        [],
        [_rule(C.RefundOrCompensationPromise, "first"), _rule(C.RefundOrCompensationPromise)],
        LLMJudgeResult(passed=False, findings=[_llm(C.RefundOrCompensationPromise)]),
        judge_error=None,
    )
    pairs = [(f.source, f.reason) for f in outcome.findings]
    assert pairs == [("rule", "first"), ("llm", "judged")]


def test_judge_error_requires_approval_and_keeps_rule_status() -> None:
    passed = evaluate_guardrails([], [], None, judge_error="LLMTimeoutError")
    assert passed.status == GuardrailStatus.Passed
    assert passed.approval_required is True
    assert passed.manual_review_reasons == ["LLM guardrail judge unavailable: LLMTimeoutError"]

    flagged = evaluate_guardrails([], [_rule(C.InternalProcess)], None, judge_error="LLMError")
    assert flagged.status == GuardrailStatus.Flagged
    assert flagged.manual_review_reasons[-1] == "LLM guardrail judge unavailable: LLMError"


def test_judge_result_and_error_together_are_rejected() -> None:
    with pytest.raises(ValueError):
        evaluate_guardrails([], [], LLMJudgeResult(passed=True), judge_error="LLMError")


def test_fixable_findings_are_reply_side_only() -> None:
    review_side = _rule(C.FinancialComplaint)
    reply_rule = _rule(C.RefundOrCompensationPromise)
    judge_fixable = _llm(C.Argumentative)
    judge_review_only = _llm(C.LegalComplaint)
    outcome = evaluate_guardrails(
        [review_side],
        [reply_rule],
        LLMJudgeResult(passed=False, findings=[judge_fixable, judge_review_only]),
        judge_error=None,
    )
    assert outcome.fixable_findings == [reply_rule, judge_fixable]
    assert len(outcome.findings) == 4


def test_review_only_findings_are_never_fixable() -> None:
    outcome = evaluate_guardrails(
        [_rule(C.MedicalComplaint), _rule(C.PersonalInformation)], [], None, judge_error=None
    )
    assert outcome.fixable_findings == []


# --- build_guardrail_feedback -----------------------------------------------------------


def test_feedback_lists_one_instruction_per_category() -> None:
    feedback = build_guardrail_feedback(
        [
            _rule(C.RefundOrCompensationPromise),
            _llm(C.RefundOrCompensationPromise),
            _rule(C.UnauthorizedCommitment),
            _rule(C.PersonalInformation),
        ]
    )
    assert feedback == (
        "Remove the refund or compensation promise; invite the customer to contact the team "
        "instead; do not commit to fixes, guarantees or timelines; do not include phone "
        "numbers, email addresses, account or ID numbers."
    )


def test_feedback_is_empty_when_nothing_fixable() -> None:
    assert build_guardrail_feedback([]) == ""
    assert build_guardrail_feedback([_rule(C.LegalComplaint)]) == ""


# --- decide_approval ------------------------------------------------------------------


def _decide(
    sentiment: Sentiment,
    *,
    outcome: GuardrailOutcome = PASSED,
    low_uniqueness: bool = False,
    voice: BrandVoice = VOICE,
    default_auto_approve: bool = True,
) -> tuple[bool, bool, list[str]]:
    decision = decide_approval(
        sentiment=sentiment,
        guardrail_outcome=outcome,
        low_uniqueness=low_uniqueness,
        brand_voice=voice,
        default_auto_approve=default_auto_approve,
    )
    return decision.approval_required, decision.auto_approved, decision.reasons


@pytest.mark.parametrize("sentiment", [Sentiment.Negative, Sentiment.Mixed])
def test_negative_and_mixed_require_approval(sentiment: Sentiment) -> None:
    reason = f"{sentiment.value} review requires human approval"
    assert _decide(sentiment) == (True, False, [reason])


def test_flagged_requires_approval_even_for_positive() -> None:
    finding = _rule(C.MisleadingPromotion, "says #1")
    flagged = evaluate_guardrails([], [finding], None, judge_error=None)
    assert _decide(Sentiment.Positive, outcome=flagged) == (
        True,
        False,
        ["Misleading Promotion: says #1"],
    )


def test_low_uniqueness_requires_approval() -> None:
    required, auto, reasons = _decide(Sentiment.Positive, low_uniqueness=True)
    assert (required, auto) == (True, False)
    assert reasons == ["Low uniqueness after maximum regeneration attempts"]


def test_judge_unavailable_requires_approval() -> None:
    outcome = evaluate_guardrails([], [], None, judge_error="LLMTimeoutError")
    required, auto, reasons = _decide(Sentiment.Positive, outcome=outcome)
    assert (required, auto) == (True, False)
    assert reasons == ["LLM guardrail judge unavailable: LLMTimeoutError"]


def test_reasons_accumulate() -> None:
    flagged = evaluate_guardrails([_rule(C.LegalComplaint, "court")], [], None, judge_error=None)
    _, _, reasons = _decide(Sentiment.Negative, outcome=flagged, low_uniqueness=True)
    assert len(reasons) == 3


def test_positive_passed_auto_approves_when_enabled() -> None:
    assert _decide(Sentiment.Positive, default_auto_approve=True) == (False, True, [])


def test_positive_passed_stays_pending_when_auto_approve_off() -> None:
    assert _decide(Sentiment.Positive, default_auto_approve=False) == (False, False, [])


def test_neutral_stays_pending_without_auto_approval() -> None:
    assert _decide(Sentiment.Neutral, default_auto_approve=True) == (False, False, [])


@pytest.mark.parametrize(
    ("brand_flag", "default", "auto"),
    [(True, False, True), (False, True, False), (None, True, True), (None, False, False)],
)
def test_brand_override_of_auto_approve(brand_flag: bool | None, default: bool, auto: bool) -> None:
    voice = BrandVoice(brand_name="ABC Cafe", auto_approve_positive=brand_flag)
    assert _decide(Sentiment.Positive, voice=voice, default_auto_approve=default) == (
        False,
        auto,
        [],
    )


def test_unexpected_script_is_fixable_with_feedback() -> None:
    finding = _rule(C.UnexpectedScript, "reply in 'ta' (TAMIL) contains BENGALI letters")
    outcome = evaluate_guardrails([], [finding], LLMJudgeResult(passed=True), judge_error=None)

    assert outcome.fixable_findings == [finding]
    assert build_guardrail_feedback([finding]) == (
        "Write the whole reply in the script of the reply language; do not mix in letters "
        "from other scripts."
    )
