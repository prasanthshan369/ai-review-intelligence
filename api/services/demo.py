"""Simulated-AI demo jobs for the "Try with sample data" action.

A demo upload never calls Gemini, even when LLM_MODE=gemini: Agent 3 runs on the fake LLM,
and replies generated from that job (and edits to them) use the fake LLM and fake
embeddings. The marker is a prefix on `jobs.input_filename`, so no schema change is needed.
"""

from core.agents.review_intelligence import ReviewIntelligenceGraph, build_review_intelligence_graph
from core.config import Settings
from core.llm import FakeStructuredLLM

DEMO_INPUT_PREFIX = "demo-sample:"


def demo_input_name(name: str) -> str:
    """Mark a job's input name as a simulated-AI demo job."""
    return name if is_demo_input(name) else f"{DEMO_INPUT_PREFIX}{name}"


def is_demo_input(input_filename: str | None) -> bool:
    return bool(input_filename) and str(input_filename).startswith(DEMO_INPUT_PREFIX)


def build_demo_review_graph(settings: Settings) -> ReviewIntelligenceGraph:
    """Agent 3 graph on the fake LLM (Mock), independent of LLM_MODE."""
    return build_review_intelligence_graph(
        FakeStructuredLLM(),
        max_corrections=settings.evidence_correction_retries,
        supported_languages=settings.review_intelligence_supported_languages,
    )
