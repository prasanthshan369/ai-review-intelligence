"""End-to-end Agent 4 pipeline in fake mode (Mock LLM + Mock embedder + Qdrant :memory:)."""

import asyncio

from core.agents.response_generator import build_response_dependencies, run_response_batch
from core.schemas import ApprovalStatus, GuardrailCategory, GuardrailStatus, RowStatus, Sentiment
from tests.unit.response_helpers import request, settings

# PDF Agent 4 section A: similar short reviews for the same store.
PDF_SECTION_A = ["Good", "Excellent", "Good Staff", "Nice Service", "Very Good Experience"]
BANK_REVIEW = "You charged me twice. Refund now or I'm going to consumer court!"


def test_pdf_section_a_reviews_and_bank_review_in_fake_mode() -> None:
    config = settings(response_embedding_dimensions=768)
    requests = [request(f"R{i}", text) for i, text in enumerate(PDF_SECTION_A, start=201)]
    requests.append(
        request("B101", BANK_REVIEW, brand="ABC Bank", stars=1, sentiment=Sentiment.Negative)
    )

    async def _main() -> None:
        deps = build_response_dependencies(config)
        try:
            result = await run_response_batch(requests, deps=deps, settings=config)
        finally:
            await deps.close()

        cafe, bank = result.results[:5], result.results[5]
        assert [r.status for r in cafe] == [RowStatus.Success] * 5
        texts = [r.reply.generated_response for r in cafe if r.reply]
        assert len(set(texts)) == 5
        assert all(r.uniqueness is not None for r in cafe)
        assert all(r.approval_status == ApprovalStatus.Pending for r in cafe)
        assert all(r.response_id is not None for r in cafe)

        assert bank.status == RowStatus.Success
        assert bank.guardrail_status == GuardrailStatus.Flagged
        assert bank.approval_required is True
        categories = {f.category for f in bank.guardrail_findings}
        expected = {GuardrailCategory.LegalComplaint, GuardrailCategory.FinancialComplaint}
        assert expected <= categories
        assert result.total == 6 and result.failed == 0

        for row in cafe:
            assert row.uniqueness is not None
            print(row.review_id, row.attempts, row.uniqueness.uniqueness_score, row.low_uniqueness)

    asyncio.run(_main())
