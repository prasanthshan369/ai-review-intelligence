import hashlib
import re
from typing import TypeVar

from pydantic import BaseModel

from core.llm.errors import LLMResponseError
from core.schemas.analysis import AttributeAnalysisResult, AttributeSentiment, ReviewAnalysis
from core.schemas.enums import Sentiment
from core.schemas.response import GeneratedReply, LLMJudgeResult

T = TypeVar("T", bound=BaseModel)

_REVIEW_OPEN = "<review>\n"
_REVIEW_CLOSE = "\n</review>"
_STAR_PATTERN = re.compile(r"^Star Rating: ([1-5])/5", re.MULTILINE)
_ATTRIBUTES_HEADER = "Configured Attributes (attribute_id | name | parent_id):"
# Clause boundaries keep each evidence quote an exact, contiguous substring of the review.
_CLAUSE_SPLIT = re.compile(r"[.,!?;।]|\s(?:but|though|however)\s", re.IGNORECASE)

_POSITIVE_WORDS = (
    "delicious", "friendly", "great", "good", "excellent", "tasty", "amazing",
    "polite", "quick", "love", "நல்லா", "அருமை", "स्वादिष्ट", "अच्छा",
)  # fmt: skip
_NEGATIVE_WORDS = (
    "cold", "noisy", "rude", "dirty", "slow", "waited", "expensive", "overpriced",
    "bad", "terrible", "poor", "அதிகம்", "धीमी", "खराब",
)  # fmt: skip
# Only IDs present in the prompt's configured catalog are emitted, so brand custom
# attributes such as `valet_parking` appear only when that brand configured them.
_ATTRIBUTE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "food_quality": ("food", "biryani", "meal", "சாப்பாடு", "खाना"),
    "taste": ("taste", "tasted", "delicious", "tasty"),
    "staff_behaviour": ("staff", "waiter", "rude", "friendly"),
    "ambience": ("noisy", "ambience", "music", "atmosphere"),
    "cleanliness": ("clean", "dirty"),
    "pricing": ("price", "bill", "expensive", "overpriced", "cost", "பில்"),
    "delivery": ("delivery",),
    "waiting_time": ("waited", "waiting", "minutes", "slow"),
    "portion_size": ("portion",),
    "valet_parking": ("parking", "valet"),
}

# Mock: the fake judge never flags; review-side and reply-side regex rules still apply.
MOCK_JUDGE_RESULT = LLMJudgeResult(passed=True, findings=[])

# Mock reply parts: picked by prompt hash, so different prompts give different replies.
_REPLY_OPENINGS = (
    "It was a pleasure to read about your visit.",
    "Your note made our day.",
    "We're glad you took a moment to tell us about your visit.",
    "Hearing about your experience means a lot to us.",
)
_REPLY_MIDDLES = (
    "Our team will be pleased to hear what you shared.",
    "We take every detail you mentioned seriously.",
    "Comments like yours help us keep improving.",
    "We have passed your words on to the people who served you.",
)
_REPLY_CLOSINGS = (
    "We hope to welcome you again soon.",
    "Looking forward to your next visit.",
    "Please drop by again whenever you can.",
    "Until next time!",
)
_REPLY_COMBINATIONS = len(_REPLY_OPENINGS) * len(_REPLY_MIDDLES) * len(_REPLY_CLOSINGS)

MOCK_ANALYSIS_NOTE = "Mock result (LLM_MODE=fake): keyword and star-rating heuristic, not Gemini."


def _extract_review_text(prompt: str) -> str:
    start = prompt.find(_REVIEW_OPEN)
    end = prompt.rfind(_REVIEW_CLOSE)
    if start == -1 or end <= start:
        raise LLMResponseError("Fake LLM could not locate <review> block in prompt")
    return prompt[start + len(_REVIEW_OPEN) : end]


def _extract_star_rating(prompt: str) -> int:
    match = _STAR_PATTERN.search(prompt)
    if match is None:
        raise LLMResponseError("Fake LLM could not locate star rating in prompt")
    return int(match.group(1))


def _extract_configured_attributes(prompt: str) -> dict[str, str]:
    """Return `attribute_id -> name` from the Node 2 prompt's configured attribute lines."""
    _, found, tail = prompt.partition(_ATTRIBUTES_HEADER)
    if not found:
        return {}
    configured: dict[str, str] = {}
    for line in tail.lstrip("\n").splitlines():
        parts = [part.strip() for part in line.split("|")]
        if len(parts) != 3:
            break
        configured[parts[0]] = parts[1]
    return configured


def _clauses(text: str) -> list[str]:
    return [clause.strip() for clause in _CLAUSE_SPLIT.split(text) if clause.strip()]


def _keyword_sentiment(text: str) -> Sentiment | None:
    lowered = text.casefold()
    positive = any(word in lowered for word in _POSITIVE_WORDS)
    negative = any(word in lowered for word in _NEGATIVE_WORDS)
    if positive and negative:
        return Sentiment.Mixed
    if positive:
        return Sentiment.Positive
    if negative:
        return Sentiment.Negative
    return None


def _star_sentiment(star_rating: int) -> Sentiment:
    if star_rating >= 4:
        return Sentiment.Positive
    if star_rating <= 2:
        return Sentiment.Negative
    return Sentiment.Neutral


def _review_sentiment(review_text: str, star_rating: int) -> Sentiment:
    found = {
        sentiment
        for clause in _clauses(review_text)
        if (sentiment := _keyword_sentiment(clause)) is not None
    }
    if not found:
        return _star_sentiment(star_rating)
    # Opposite clause sentiments (e.g. "food great but too noisy") make the review Mixed.
    return found.pop() if len(found) == 1 else Sentiment.Mixed


def _build_review_analysis(prompt: str) -> ReviewAnalysis:
    review_text = _extract_review_text(prompt)
    star_rating = _extract_star_rating(prompt)
    sentiment = _review_sentiment(review_text, star_rating)
    clauses = _clauses(review_text)
    positives = [c for c in clauses if _keyword_sentiment(c) == Sentiment.Positive]
    negatives = [c for c in clauses if _keyword_sentiment(c) == Sentiment.Negative]
    return ReviewAnalysis(
        overall_sentiment=sentiment,
        overall_confidence=0.5,
        customer_experience=f"{sentiment.value} experience (mock)",
        key_topics=sorted(
            attr_id
            for attr_id, words in _ATTRIBUTE_KEYWORDS.items()
            if any(word in review_text.casefold() for word in words)
        ),
        positive_aspects=positives,
        negative_aspects=negatives,
        complaint_categories=["General complaint"] if negatives else [],
        customer_intent="Not stated",
        ai_analysis=MOCK_ANALYSIS_NOTE,
    )


def _mock_reply_text(index: int) -> str:
    rest, opening = divmod(index % _REPLY_COMBINATIONS, len(_REPLY_OPENINGS))
    closing, middle = divmod(rest, len(_REPLY_MIDDLES))
    return f"{_REPLY_OPENINGS[opening]} {_REPLY_MIDDLES[middle]} {_REPLY_CLOSINGS[closing]}"


def _build_generated_reply(prompt: str) -> GeneratedReply:
    """Mock reply chosen by sha256(prompt); skips texts already quoted in the prompt, so a
    regeneration prompt (which quotes the previous draft) always gets a new reply."""
    start = int.from_bytes(hashlib.sha256(prompt.encode("utf-8")).digest()[:8], "big")
    text = _mock_reply_text(start)
    for offset in range(_REPLY_COMBINATIONS):
        text = _mock_reply_text(start + offset)
        if text not in prompt:
            break
    return GeneratedReply(
        generated_response=text,
        response_language="en",
        contextual_relevance=0.8,
        approval_required=False,
    )


def _build_attribute_result(prompt: str) -> AttributeAnalysisResult:
    review_text = _extract_review_text(prompt)
    star_rating = _extract_star_rating(prompt)
    configured = _extract_configured_attributes(prompt)
    attributes: list[AttributeSentiment] = []
    for attr_id, words in _ATTRIBUTE_KEYWORDS.items():
        if attr_id not in configured:
            continue
        clause = next(
            (c for c in _clauses(review_text) if any(w in c.casefold() for w in words)),
            None,
        )
        if clause is None:
            continue
        sentiment = _keyword_sentiment(clause) or _star_sentiment(star_rating)
        name = configured[attr_id]
        attributes.append(
            AttributeSentiment(
                attribute_id=attr_id,
                attribute=name,
                attribute_category="mock",
                sentiment=sentiment,
                confidence=0.5,
                customer_feedback=f"{sentiment.value} mention of {name} (mock)",
                evidence=clause,
                recommended_improvement_area=(
                    f"Improve {name}"
                    if sentiment in (Sentiment.Negative, Sentiment.Mixed)
                    else None
                ),
            )
        )
    return AttributeAnalysisResult(attributes=attributes)


class FakeStructuredLLM:
    """Deterministic, network-free `StructuredLLM` for UI/dev testing (LLM_MODE=fake).

    Results are mock heuristics parsed from the Agent 3 prompts, never Gemini output.
    The Agent 4 guardrail judge always passes (`MOCK_JUDGE_RESULT`); Agent 4 replies are
    hash-picked mock sentences, not Gemini output.
    """

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        result: BaseModel
        if response_model is ReviewAnalysis:
            result = _build_review_analysis(prompt)
        elif response_model is AttributeAnalysisResult:
            result = _build_attribute_result(prompt)
        elif response_model is GeneratedReply:
            result = _build_generated_reply(prompt)
        elif response_model is LLMJudgeResult:
            result = MOCK_JUDGE_RESULT
        else:
            raise LLMResponseError(
                f"Fake LLM does not support response model {response_model.__name__}"
            )
        return response_model.model_validate(result.model_dump())
