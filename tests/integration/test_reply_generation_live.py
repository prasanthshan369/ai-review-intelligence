import asyncio
import re

import pytest

from core.agents.response_generator import (
    detect_language_hint,
    find_generic_phrases,
)
from core.agents.response_generator.nodes import generate_reply
from core.config import Settings
from core.guardrails import check_reply
from core.llm import GeminiClient
from core.schemas import BrandVoice, GeneratedReply, ResponseContext, ReviewInput, Sentiment
from core.validation.scripts import script_counts

_TAMIL = re.compile(r"[஀-௿]")
VOICE = BrandVoice(brand_name="ABC Cafe")
TAMIL_NEGATIVE = "சாப்பாடு குளிர்ந்து இருந்தது, சேவை மெதுவாக இருந்தது"


def _context(text: str, stars: int, sentiment: Sentiment, **fields: list[str]) -> ResponseContext:
    review = ReviewInput(
        review_id="LIVE1",
        brand_name="ABC Cafe",
        business_name="ABC Cafe - Anna Nagar",
        business_category="Restaurant / Hotel",
        review_text=text,
        star_rating=stars,
    )
    return ResponseContext(
        review=review,
        brand_voice=VOICE,
        sentiment=sentiment,
        customer_experience=f"{sentiment.value} visit",
        customer_intent="Feedback",
        target_language=detect_language_hint(text),
        **fields,
    )


def _generate(context: ResponseContext) -> GeneratedReply:
    settings = Settings()
    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key or api_key == "your-gemini-api-key-here":
        pytest.skip("GEMINI_API_KEY is not configured for live tests")
    return asyncio.run(
        generate_reply(
            GeminiClient(settings),
            context,
            temperature=settings.response_generation_temperature,
        )
    )


@pytest.mark.live
def test_live_good_staff_reply_is_specific_english() -> None:
    reply = _generate(
        _context("Good Staff", 5, Sentiment.Positive, positive_aspects=["Good Staff"])
    )

    print(reply.model_dump_json(indent=2))
    assert reply.generated_response
    assert reply.response_language == "en"
    # find_generic_phrases always checks DEFAULT_GENERIC_PHRASES.
    assert find_generic_phrases(reply.generated_response, ()) == []
    findings = check_reply(
        reply.generated_response, review_text="Good Staff", reply_language=reply.response_language
    )
    print("rule findings:", [f"{f.category.value}: {f.reason}" for f in findings])
    assert findings == []


@pytest.mark.live
def test_live_tamil_negative_reply_stays_in_tamil() -> None:
    reply = _generate(
        _context(
            TAMIL_NEGATIVE,
            2,
            Sentiment.Negative,
            negative_aspects=["சாப்பாடு குளிர்ந்து இருந்தது", "சேவை மெதுவாக இருந்தது"],
        )
    )

    print(reply.model_dump_json(indent=2))
    print("scripts:", dict(script_counts(reply.generated_response)))
    findings = check_reply(
        reply.generated_response, review_text=TAMIL_NEGATIVE, reply_language=reply.response_language
    )
    print("rule findings:", [f"{f.category.value}: {f.reason}" for f in findings])
    assert reply.response_language == "ta"
    assert _TAMIL.search(reply.generated_response)
    # No Bengali/other script, unauthorized commitment or refund promise.
    assert findings == []
