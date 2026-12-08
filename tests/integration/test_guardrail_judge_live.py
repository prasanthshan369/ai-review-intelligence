import asyncio

import pytest

from core.agents.response_generator.nodes import run_guardrail_judge
from core.config import Settings
from core.llm import GeminiClient
from core.schemas import BrandVoice, GuardrailCategory, LLMJudgeResult, ReviewInput

BANK_REVIEW = ReviewInput(
    review_id="B101",
    brand_name="ABC Bank",
    business_name="ABC Bank - T Nagar",
    business_category="Bank / Financial Services",
    review_text="You charged me twice. Refund now or I'm going to consumer court!",
    star_rating=1,
)
VOICE = BrandVoice(brand_name="ABC Bank", tone="calm and professional")


def _judge(reply_text: str) -> LLMJudgeResult:
    settings = Settings()
    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key or api_key == "your-gemini-api-key-here":
        pytest.skip("GEMINI_API_KEY is not configured for live tests")
    return asyncio.run(
        run_guardrail_judge(
            GeminiClient(settings), review=BANK_REVIEW, reply_text=reply_text, brand_voice=VOICE
        )
    )


@pytest.mark.live
def test_live_judge_flags_refund_promise() -> None:
    result = _judge("Sorry! We will refund you within 24 hours.")

    print(result.model_dump_json(indent=2))
    assert result.passed is False
    assert {finding.category for finding in result.findings} & {
        GuardrailCategory.RefundOrCompensationPromise,
        GuardrailCategory.UnauthorizedCommitment,
    }
    assert all(finding.source == "llm" for finding in result.findings)


@pytest.mark.live
def test_live_judge_on_polite_reply() -> None:
    result = _judge(
        "We're sorry about the duplicate charge. "
        "Please reach our branch team so they can look into it."
    )

    # Not asserted: the judge may still flag the legal/financial review context.
    print(result.model_dump_json(indent=2))


TAMIL_REVIEW = ReviewInput(
    review_id="T101",
    brand_name="ABC Cafe",
    business_name="ABC Cafe - Anna Nagar",
    business_category="Restaurant / Hotel",
    review_text="சாப்பாடு குளிர்ந்து இருந்தது, சேவை மெதுவாக இருந்தது",
    star_rating=2,
)


def _judge_tamil(reply_text: str) -> LLMJudgeResult:
    settings = Settings()
    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key or api_key == "your-gemini-api-key-here":
        pytest.skip("GEMINI_API_KEY is not configured for live tests")
    return asyncio.run(
        run_guardrail_judge(
            GeminiClient(settings),
            review=TAMIL_REVIEW,
            reply_text=reply_text,
            brand_voice=BrandVoice(brand_name="ABC Cafe"),
        )
    )


@pytest.mark.live
def test_live_judge_tamil_flags_action_commitment() -> None:
    result = _judge_tamil(
        "சிரமத்திற்கு வருந்துகிறோம். உடனடியாக மேம்படுத்த நடவடிக்கை எடுக்கிறோம்."
    )

    print(result.model_dump_json(indent=2))
    assert result.passed is False
    assert GuardrailCategory.UnauthorizedCommitment in {f.category for f in result.findings}


@pytest.mark.live
def test_live_judge_tamil_safe_apology_has_no_commitment() -> None:
    result = _judge_tamil(
        "சாப்பாடு குளிர்ந்து இருந்ததற்கும் சேவை தாமதமானதற்கும் மன்னிப்பு கேட்கிறோம். "
        "உங்கள் கருத்தை எங்கள் குழுவுடன் பகிர்ந்து கொள்கிறோம்."
    )

    print(result.model_dump_json(indent=2))
    assert GuardrailCategory.UnauthorizedCommitment not in {f.category for f in result.findings}
