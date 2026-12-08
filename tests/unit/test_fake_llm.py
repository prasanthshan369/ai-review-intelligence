import asyncio
import logging
import tempfile
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from api.main import _build_review_intelligence_graph_if_configured
from core.agents.response_generator.prompts import build_generation_prompt
from core.agents.review_intelligence import build_review_intelligence_graph, run_agent3_batch
from core.agents.review_intelligence.prompts.attribute_level import build_attribute_level_prompt
from core.agents.review_intelligence.prompts.review_level import build_review_level_prompt
from core.attributes import AttributeCatalog
from core.config import Settings
from core.excel import read_reviews_excel
from core.llm import FakeStructuredLLM, LLMResponseError
from core.schemas import (
    AttributeAnalysisResult,
    AttributeDefinition,
    BatchAnalysisResponse,
    BrandVoice,
    GeneratedReply,
    LLMJudgeResult,
    ResponseContext,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)
from scripts.make_sample_input import build_sample_workbook
from scripts.make_ui_sample import UI_SAMPLE_ROWS

_VALET = AttributeDefinition(
    attribute_id="valet_parking",
    name="Valet Parking",
    category="Restaurant / Hotel",
)


def _catalog(with_valet: bool) -> AttributeCatalog:
    catalog = AttributeCatalog()
    if with_valet:
        catalog.add_custom_attribute("Spice Garden", _VALET)
    return catalog


def _run_sample(with_valet: bool) -> tuple[list[ReviewInput], BatchAnalysisResponse]:
    # Built from the generator's fixed 5-review rows (Tamil and valet-parking cases included),
    # not from data/samples/spice_garden_ui_test.xlsx, which is a demo file that may be edited.
    with tempfile.TemporaryDirectory() as tmp:
        workbook = Path(tmp) / "spice_garden_ui_test.xlsx"
        build_sample_workbook(workbook, UI_SAMPLE_ROWS)
        reviews = read_reviews_excel(workbook).reviews
    graph = build_review_intelligence_graph(FakeStructuredLLM())
    batch = asyncio.run(run_agent3_batch(reviews, _catalog(with_valet), graph))
    return reviews, batch


def _review(text: str = "Food was great.", stars: int = 4) -> ReviewInput:
    return ReviewInput(
        review_id="X1",
        brand_name="Spice Garden",
        business_name="Spice Garden",
        business_category="Restaurant / Hotel",
        review_text=text,
        star_rating=stars,
    )


def test_llm_mode_defaults_to_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_MODE", raising=False)
    assert Settings(_env_file=None).llm_mode == "gemini"  # type: ignore[call-arg]


def test_llm_mode_rejects_unknown_value() -> None:
    with pytest.raises(ValidationError):
        Settings(llm_mode="openai")  # type: ignore[arg-type]


def test_fake_mode_end_to_end_on_spice_garden_sample() -> None:
    reviews, batch = _run_sample(with_valet=True)

    assert [r.review_id for r in reviews] == ["SG1", "SG2", "SG3", "SG4", "SG5"]
    assert (batch.total, batch.succeeded, batch.failed) == (5, 5, 0)
    by_id = {result.review_id: result for result in batch.results}
    expected = {
        "SG1": Sentiment.Positive,
        "SG2": Sentiment.Negative,
        "SG3": Sentiment.Mixed,
        "SG4": Sentiment.Mixed,
        "SG5": Sentiment.Negative,
    }
    texts = {r.review_id: r.review_text for r in reviews}
    for review_id, sentiment in expected.items():
        result = by_id[review_id]
        assert result.status == RowStatus.Success
        assert result.analysis is not None
        assert result.analysis.overall_sentiment == sentiment
        assert result.evidence_issues == []
        assert result.attributes
        for attr in result.attributes:
            assert attr.evidence in texts[review_id]

    sg3 = {a.attribute_id: a.sentiment for a in by_id["SG3"].attributes}
    assert sg3["food_quality"] == Sentiment.Positive
    assert sg3["ambience"] == Sentiment.Negative
    sg4 = {a.attribute_id: a.sentiment for a in by_id["SG4"].attributes}
    assert sg4 == {"food_quality": Sentiment.Positive, "pricing": Sentiment.Negative}
    valet = next(a for a in by_id["SG5"].attributes if a.attribute_id == "valet_parking")
    assert valet.sentiment == Sentiment.Negative
    assert valet.is_new is False
    assert valet.recommended_improvement_area == "Improve Valet Parking"


def test_fake_mode_skips_valet_parking_when_brand_has_no_custom_attribute() -> None:
    _, batch = _run_sample(with_valet=False)

    sg5 = next(result for result in batch.results if result.review_id == "SG5")
    assert [a.attribute_id for a in sg5.attributes] == ["waiting_time"]


def test_fake_llm_is_deterministic() -> None:
    _, first = _run_sample(with_valet=True)
    _, second = _run_sample(with_valet=True)

    assert [r.model_dump(exclude={"processing_date"}) for r in first.results] == [
        r.model_dump(exclude={"processing_date"}) for r in second.results
    ]


def test_fake_llm_falls_back_to_star_rating_without_keywords() -> None:
    llm = FakeStructuredLLM()
    cases = ((5, Sentiment.Positive), (3, Sentiment.Neutral), (1, Sentiment.Negative))
    for stars, sentiment in cases:
        prompt = build_review_level_prompt(_review("We visited on Sunday.", stars))
        analysis = asyncio.run(llm.generate_structured(prompt, ReviewAnalysis))
        assert analysis.overall_sentiment == sentiment
        assert analysis.complaint_categories == []


def test_fake_llm_returns_no_attributes_without_configured_catalog() -> None:
    review = _review()
    analysis = asyncio.run(
        FakeStructuredLLM().generate_structured(build_review_level_prompt(review), ReviewAnalysis)
    )
    prompt = build_attribute_level_prompt(review, analysis, [])

    result = asyncio.run(FakeStructuredLLM().generate_structured(prompt, AttributeAnalysisResult))

    assert result.attributes == []


def test_fake_llm_rejects_unsupported_response_model() -> None:
    prompt = build_review_level_prompt(_review())
    with pytest.raises(LLMResponseError, match="does not support"):
        asyncio.run(FakeStructuredLLM().generate_structured(prompt, AttributeDefinition))


def test_fake_llm_rejects_prompt_without_review_block() -> None:
    with pytest.raises(LLMResponseError, match="<review>"):
        asyncio.run(FakeStructuredLLM().generate_structured("Star Rating: 3/5", ReviewAnalysis))


def test_api_builds_fake_graph_without_api_key_and_warns(
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = Settings(llm_mode="fake", gemini_api_key=SecretStr(""), database_url="")

    with caplog.at_level(logging.WARNING, logger="api.main"):
        graph = _build_review_intelligence_graph_if_configured(settings)

    assert graph is not None
    assert "LLM_MODE=fake: results are mock" in caplog.text


def test_api_gemini_mode_without_key_stays_disabled() -> None:
    settings = Settings(llm_mode="gemini", gemini_api_key=SecretStr(""), database_url="")

    assert _build_review_intelligence_graph_if_configured(settings) is None


def test_fake_llm_guardrail_judge_always_passes() -> None:
    result = asyncio.run(
        FakeStructuredLLM().generate_structured("any judge prompt", LLMJudgeResult)
    )

    assert result == LLMJudgeResult(passed=True, findings=[])


def test_fake_llm_generated_reply_is_deterministic_and_prompt_specific() -> None:
    def prompt(text: str) -> str:
        return build_generation_prompt(
            ResponseContext(
                review=_review(text),
                brand_voice=BrandVoice(brand_name=_review(text).brand_name),
                sentiment=Sentiment.Positive,
                customer_experience="Good visit",
                customer_intent="Praise",
            )
        )

    llm = FakeStructuredLLM()
    first = asyncio.run(llm.generate_structured(prompt("Good Staff"), GeneratedReply))
    again = asyncio.run(llm.generate_structured(prompt("Good Staff"), GeneratedReply))
    other = asyncio.run(llm.generate_structured(prompt("Nice Service"), GeneratedReply))

    assert first == again
    assert other.generated_response != first.generated_response
    assert first.response_language == "en"
    assert first.contextual_relevance == 0.8
    assert first.approval_required is False


def test_fake_llm_reply_skips_text_already_in_prompt() -> None:
    llm = FakeStructuredLLM()
    first = asyncio.run(llm.generate_structured("prompt", GeneratedReply))
    retry_prompt = f"prompt\nPrevious Draft: {first.generated_response}"
    retried = asyncio.run(llm.generate_structured(retry_prompt, GeneratedReply))

    assert retried.generated_response != first.generated_response
