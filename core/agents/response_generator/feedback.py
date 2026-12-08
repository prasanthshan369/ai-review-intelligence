"""Merge uniqueness and guardrail problems into one regeneration instruction (pure)."""

from collections.abc import Sequence

from core.agents.response_generator.uniqueness import build_regeneration_feedback
from core.guardrails import build_guardrail_feedback
from core.schemas import GuardrailFinding, UniquenessCheck


def build_combined_feedback(
    uniqueness_check: UniquenessCheck | None,
    fixable_findings: Sequence[GuardrailFinding],
) -> str | None:
    """Feedback for the REGENERATION prompt section; None when there is nothing to fix.

    Guardrail fixes come first: a safe reply matters more than a fresh one.
    """
    parts = [
        build_guardrail_feedback(fixable_findings),
        build_regeneration_feedback(uniqueness_check) if uniqueness_check else "",
    ]
    combined = " ".join(part for part in parts if part)
    return combined or None
