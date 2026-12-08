import pytest

from core.agents.response_generator import select_final_attempt, should_run_judge
from core.schemas import (
    AttemptRecord,
    GuardrailCategory,
    GuardrailFinding,
    UniquenessCheck,
    UniquenessResult,
)
from tests.unit.response_helpers import reply

REFUND = GuardrailFinding(
    source="rule", category=GuardrailCategory.RefundOrCompensationPromise, reason="refund"
)


def _attempt(n: int, similarity: float, *, findings: bool = False) -> AttemptRecord:
    return AttemptRecord(
        attempt=n,
        reply=reply(f"Reply {n}"),
        uniqueness=UniquenessCheck(
            result=UniquenessResult(
                max_similarity=similarity,
                store_max_similarity=0.0,
                uniqueness_score=round(1.0 - similarity, 4),
                threshold=0.85,
            ),
            vector=[1.0],
        ),
        reply_findings=[REFUND] if findings else [],
    )


@pytest.mark.parametrize(
    ("enabled", "language", "expected"),
    [
        (True, "en", True),
        (False, "en", False),
        (False, "EN-in", False),
        (False, "ta", True),
        (False, "hi", True),
        (True, "ta", True),
    ],
)
def test_should_run_judge(enabled: bool, language: str, expected: bool) -> None:
    assert should_run_judge(judge_enabled=enabled, response_language=language) is expected


def test_select_prefers_attempt_without_findings_even_if_less_unique() -> None:
    attempts = [_attempt(1, 0.2, findings=True), _attempt(2, 0.9), _attempt(3, 0.95)]

    assert select_final_attempt(attempts) == 1


def test_select_lowest_similarity_then_earliest() -> None:
    assert select_final_attempt([_attempt(1, 0.9), _attempt(2, 0.88), _attempt(3, 0.88)]) == 1


def test_select_falls_back_to_all_attempts_when_every_one_has_findings() -> None:
    attempts = [_attempt(1, 0.5, findings=True), _attempt(2, 0.3, findings=True)]

    assert select_final_attempt(attempts) == 1


def test_select_rejects_empty() -> None:
    with pytest.raises(ValueError):
        select_final_attempt([])
