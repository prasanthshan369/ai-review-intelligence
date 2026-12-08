import asyncio
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from core.agents.response_generator.nodes import generate_reply
from core.agents.response_generator.prompts import SYSTEM_INSTRUCTION
from core.llm import FakeStructuredLLM, LLMRateLimitError, LLMResponseError
from core.schemas import BrandVoice, GeneratedReply, ResponseContext, ReviewInput, Sentiment

T = TypeVar("T", bound=BaseModel)

CONTEXT = ResponseContext(
    review=ReviewInput(
        review_id="R201",
        brand_name="ABC Cafe",
        business_name="ABC Cafe - Anna Nagar",
        business_category="Restaurant / Hotel",
        review_text="Good Staff",
        star_rating=5,
    ),
    brand_voice=BrandVoice(brand_name="ABC Cafe"),
    sentiment=Sentiment.Positive,
    customer_experience="Friendly staff",
    customer_intent="Praise",
)
GOOD_REPLY = "Our team will be delighted to hear your appreciation!"


class _ScriptedLLM:
    def __init__(self, outcome: GeneratedReply | BaseException) -> None:
        self._outcome = outcome
        self.calls: list[dict[str, Any]] = []

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        self.calls.append(
            {
                "prompt": prompt,
                "model": response_model,
                "system": system_instruction,
                "temperature": temperature,
            }
        )
        if isinstance(self._outcome, BaseException):
            raise self._outcome
        return response_model.model_validate(self._outcome.model_dump())


def _reply(text: str = GOOD_REPLY, **overrides: Any) -> GeneratedReply:
    data: dict[str, Any] = {
        "generated_response": text,
        "response_language": "en",
        "contextual_relevance": 0.9,
        "approval_required": False,
    }
    data.update(overrides)
    return GeneratedReply(**data)


def _generate(llm: Any, **kwargs: Any) -> GeneratedReply:
    return asyncio.run(generate_reply(llm, CONTEXT, temperature=0.7, **kwargs))


def test_returns_validated_reply_with_system_instruction_and_temperature() -> None:
    llm = _ScriptedLLM(_reply())

    reply = _generate(llm)

    assert reply.generated_response == GOOD_REPLY
    call = llm.calls[0]
    assert call["model"] is GeneratedReply
    assert call["system"] == SYSTEM_INSTRUCTION
    assert call["temperature"] == 0.7
    assert "<review>\nGood Staff\n</review>" in call["prompt"]
    assert "REGENERATION:" not in call["prompt"]


def test_language_is_normalised() -> None:
    reply = _generate(_ScriptedLLM(_reply(response_language=" TA ")))

    assert reply.response_language == "ta"


def test_model_approval_flag_is_kept() -> None:
    llm = _ScriptedLLM(
        _reply(approval_required=True, manual_review_reason="Customer mentions a lawyer")
    )

    reply = _generate(llm)

    assert reply.approval_required is True
    assert reply.manual_review_reason == "Customer mentions a lawyer"


def test_regeneration_passes_draft_and_feedback() -> None:
    llm = _ScriptedLLM(_reply())

    _generate(llm, previous_draft="Thank you for your feedback.", feedback="Too generic.")

    assert "REGENERATION:" in llm.calls[0]["prompt"]
    assert "Feedback: Too generic." in llm.calls[0]["prompt"]


def test_same_draft_on_regeneration_raises() -> None:
    llm = _ScriptedLLM(_reply("our team will be DELIGHTED to hear your   appreciation!"))

    with pytest.raises(LLMResponseError, match="same draft"):
        _generate(llm, previous_draft=GOOD_REPLY, feedback="Too similar to an earlier reply.")


def test_llm_error_propagates() -> None:
    with pytest.raises(LLMRateLimitError):
        _generate(_ScriptedLLM(LLMRateLimitError("quota")))


def test_fake_llm_regeneration_gives_new_reply() -> None:
    first = _generate(FakeStructuredLLM())
    second = _generate(
        FakeStructuredLLM(),
        previous_draft=first.generated_response,
        feedback="Too similar to an earlier reply.",
    )

    assert second.generated_response != first.generated_response
