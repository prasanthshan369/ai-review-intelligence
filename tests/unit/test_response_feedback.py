from core.agents.response_generator import build_combined_feedback
from core.schemas import GuardrailCategory, GuardrailFinding, UniquenessCheck, UniquenessResult

REFUND = GuardrailFinding(
    source="rule",
    category=GuardrailCategory.RefundOrCompensationPromise,
    reason="reply promises 'we will refund'",
)


def _check(max_similarity: float = 0.2, generic: list[str] | None = None) -> UniquenessCheck:
    return UniquenessCheck(
        result=UniquenessResult(
            max_similarity=max_similarity,
            store_max_similarity=0.0,
            uniqueness_score=round(1.0 - max_similarity, 4),
            threshold=0.85,
            most_similar_response_id="r-1",
        ),
        vector=[1.0, 0.0],
        most_similar_text="Our team will be delighted to hear your appreciation!",
        generic_phrases=generic or [],
    )


def test_uniqueness_only() -> None:
    feedback = build_combined_feedback(_check(max_similarity=0.93), [])

    assert feedback is not None
    assert "too similar (similarity 0.93" in feedback
    assert "refund" not in feedback


def test_guardrail_only() -> None:
    feedback = build_combined_feedback(_check(), [REFUND])

    assert feedback is not None
    assert feedback.startswith("Remove the refund or compensation promise")
    assert "too similar" not in feedback


def test_guardrail_only_without_uniqueness_check() -> None:
    assert build_combined_feedback(None, [REFUND]) is not None


def test_both_guardrail_first() -> None:
    feedback = build_combined_feedback(
        _check(generic=["thank you for your valuable feedback"]), [REFUND]
    )

    assert feedback is not None
    assert feedback.index("Remove the refund") < feedback.index("generic phrasing")


def test_nothing_to_fix_is_none() -> None:
    assert build_combined_feedback(_check(), []) is None
    assert build_combined_feedback(None, []) is None
