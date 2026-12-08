from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from core.config import Settings
from core.schemas import (
    MAX_RESPONSE_CHARS,
    Agent3Output,
    ApprovalStatus,
    BrandVoice,
    GeneratedReply,
    GuardrailCategory,
    GuardrailFinding,
    GuardrailStatus,
    LLMJudgeResult,
    PublishingStatus,
    ResponseOutput,
    ResponseRequest,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
    SimilarityHit,
    StoredResponse,
    UniquenessResult,
)

_NOW = datetime(2026, 12, 8, 10, 30, tzinfo=UTC)


def _review(**overrides: Any) -> ReviewInput:
    data: dict[str, Any] = {
        "review_id": "R201",
        "brand_name": "ABC Cafe",
        "business_name": "ABC Cafe - Anna Nagar",
        "business_category": "Restaurant / Hotel",
        "review_text": "Good Staff",
        "star_rating": 5,
        "gbp_location_id": "locations/123",
        "reviewer_name": "Priya",
        "review_date": date(2026, 12, 1),
    }
    data.update(overrides)
    return ReviewInput(**data)


def _analysis(**overrides: Any) -> Agent3Output:
    data: dict[str, Any] = {
        "review_id": "R201",
        "status": RowStatus.Success,
        "analysis": ReviewAnalysis(
            overall_sentiment=Sentiment.Positive,
            overall_confidence=0.93,
            customer_experience="Customer appreciated the staff.",
            key_topics=["staff"],
            positive_aspects=["good staff"],
            negative_aspects=[],
            complaint_categories=[],
            customer_intent="Praise the staff.",
            ai_analysis="Short positive review about staff.",
        ),
        "processing_date": _NOW,
    }
    data.update(overrides)
    return Agent3Output(**data)


def _reply(**overrides: Any) -> GeneratedReply:
    data: dict[str, Any] = {
        "generated_response": (
            "Our team will be delighted to hear your appreciation, Priya. "
            "Great experiences start with great people!"
        ),
        "response_language": "English",
        "contextual_relevance": 0.9,
        "approval_required": False,
    }
    data.update(overrides)
    return GeneratedReply(**data)


def _uniqueness(**overrides: Any) -> UniquenessResult:
    data: dict[str, Any] = {
        "max_similarity": 0.42,
        "store_max_similarity": 0.31,
        "uniqueness_score": 0.58,
        "threshold": 0.85,
        "most_similar_response_id": "resp-9",
    }
    data.update(overrides)
    return UniquenessResult(**data)


def _finding(**overrides: Any) -> GuardrailFinding:
    data: dict[str, Any] = {
        "source": "rule",
        "category": GuardrailCategory.RefundOrCompensationPromise,
        "reason": "Reply promises a refund without authorization.",
    }
    data.update(overrides)
    return GuardrailFinding(**data)


def _output(**overrides: Any) -> ResponseOutput:
    data: dict[str, Any] = {
        "review_id": "R201",
        "business_name": "ABC Cafe - Anna Nagar",
        "review_sentiment": Sentiment.Positive,
        "status": RowStatus.Success,
        "response_id": UUID("8f14e45f-ceea-467f-a0e6-5d8b3b1b2f3a"),
        "reply": _reply(),
        "uniqueness": _uniqueness(),
        "attempts": 1,
        "guardrail_status": GuardrailStatus.Passed,
        "processing_date": _NOW,
    }
    data.update(overrides)
    return ResponseOutput(**data)


def _failed_output(**overrides: Any) -> ResponseOutput:
    data: dict[str, Any] = {
        "review_id": "R202",
        "business_name": "ABC Cafe - Anna Nagar",
        "status": RowStatus.Failed,
        "error_details": "Agent 3 analysis failed: LLM timeout",
        "processing_date": _NOW,
    }
    data.update(overrides)
    return ResponseOutput(**data)


# --- Enums -------------------------------------------------------------------


def test_status_enum_values_match_pdf_output_columns() -> None:
    assert [s.value for s in GuardrailStatus] == ["Passed", "Flagged"]
    assert [s.value for s in ApprovalStatus] == ["Pending", "Approved", "Rejected"]
    assert {s.value for s in PublishingStatus} == {"Published", "Failed", "Pending"}


# --- BrandVoice / ResponseRequest ---------------------------------------------


def test_brand_voice_defaults() -> None:
    voice = BrandVoice(brand_name="  ABC Cafe  ")
    assert voice.brand_name == "ABC Cafe"
    assert voice.tone == "warm and professional"
    assert voice.preferred_language is None
    assert voice.response_templates == []


def test_response_request_reuses_agent3_contract() -> None:
    request = ResponseRequest(
        review=_review(), analysis=_analysis(), brand_voice=BrandVoice(brand_name="ABC Cafe")
    )
    assert request.analysis.analysis is not None
    assert request.analysis.analysis.overall_sentiment == Sentiment.Positive


def test_response_request_accepts_failed_agent3_output() -> None:
    failed = _analysis(status=RowStatus.Failed, analysis=None, error="LLM timeout")
    request = ResponseRequest(
        review=_review(), analysis=failed, brand_voice=BrandVoice(brand_name="ABC Cafe")
    )
    assert request.analysis.status == RowStatus.Failed


def test_response_request_rejects_review_id_mismatch() -> None:
    with pytest.raises(ValidationError, match="review_id"):
        ResponseRequest(
            review=_review(),
            analysis=_analysis(review_id="R999"),
            brand_voice=BrandVoice(brand_name="ABC Cafe"),
        )


def test_response_request_rejects_brand_mismatch() -> None:
    with pytest.raises(ValidationError, match="brand_name"):
        ResponseRequest(
            review=_review(), analysis=_analysis(), brand_voice=BrandVoice(brand_name="XYZ")
        )


def test_brand_voice_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        BrandVoice.model_validate({"brand_name": "ABC Cafe", "sign_off": "Team ABC"})


# --- GeneratedReply -------------------------------------------------------------


def test_generated_reply_requires_reason_when_approval_required() -> None:
    with pytest.raises(ValidationError, match="manual_review_reason"):
        _reply(approval_required=True)
    reply = _reply(approval_required=True, manual_review_reason="Legal complaint")
    assert reply.manual_review_reason == "Legal complaint"


@pytest.mark.parametrize("text", ["", "   ", "x" * (MAX_RESPONSE_CHARS + 1)])
def test_generated_reply_rejects_empty_or_oversized_text(text: str) -> None:
    with pytest.raises(ValidationError):
        _reply(generated_response=text)


@pytest.mark.parametrize("relevance", [-0.1, 1.1])
def test_generated_reply_rejects_relevance_out_of_range(relevance: float) -> None:
    with pytest.raises(ValidationError):
        _reply(contextual_relevance=relevance)


def test_generated_reply_accepts_regional_language() -> None:
    reply = _reply(generated_response="உங்கள் பாராட்டுக்கு நன்றி!", response_language="Tamil")
    assert reply.response_language == "Tamil"


# --- Guardrails -----------------------------------------------------------------


def test_llm_judge_pass_without_findings() -> None:
    assert LLMJudgeResult(passed=True).findings == []


@pytest.mark.parametrize(
    ("passed", "findings"),
    [(False, []), (True, [{"source": "llm", "category": "Argumentative", "reason": "argues"}])],
)
def test_llm_judge_rejects_inconsistent_verdict(
    passed: bool, findings: list[dict[str, str]]
) -> None:
    with pytest.raises(ValidationError, match="passed"):
        LLMJudgeResult.model_validate({"passed": passed, "findings": findings})


def test_guardrail_finding_rejects_unknown_category_and_source() -> None:
    with pytest.raises(ValidationError):
        _finding(category="Spam")
    with pytest.raises(ValidationError):
        _finding(source="human")


# --- UniquenessResult -----------------------------------------------------------


def test_uniqueness_score_is_one_minus_max_similarity() -> None:
    result = _uniqueness(max_similarity=0.92, store_max_similarity=0.92, uniqueness_score=0.08)
    assert result.is_unique is False


def test_uniqueness_at_threshold_is_still_unique() -> None:
    result = _uniqueness(max_similarity=0.85, store_max_similarity=0.5, uniqueness_score=0.15)
    assert result.is_unique is True


def test_uniqueness_with_empty_history() -> None:
    result = _uniqueness(
        max_similarity=0.0,
        store_max_similarity=0.0,
        uniqueness_score=1.0,
        most_similar_response_id=None,
    )
    assert result.is_unique is True


def test_uniqueness_rejects_wrong_score() -> None:
    with pytest.raises(ValidationError, match="uniqueness_score"):
        _uniqueness(uniqueness_score=0.5)


def test_uniqueness_rejects_store_above_brand_similarity() -> None:
    with pytest.raises(ValidationError, match="store_max_similarity"):
        _uniqueness(store_max_similarity=0.6)


@pytest.mark.parametrize("field", ["max_similarity", "store_max_similarity"])
def test_uniqueness_rejects_negative_similarity(field: str) -> None:
    with pytest.raises(ValidationError):
        _uniqueness(**{field: -0.1})


# --- ResponseOutput -------------------------------------------------------------


def test_success_output_defaults_to_pending_approval_and_publishing() -> None:
    output = _output()
    assert output.approval_status == ApprovalStatus.Pending
    assert output.publishing_status == PublishingStatus.Pending
    assert output.published_at is None


def test_failed_output_without_reply_is_valid() -> None:
    output = _failed_output()
    assert output.reply is None
    assert output.guardrail_status is None


def test_success_output_requires_reply_uniqueness_and_guardrails() -> None:
    for missing in ("reply", "uniqueness", "guardrail_status"):
        with pytest.raises(ValidationError, match="required on Success"):
            _output(**{missing: None})


def test_success_output_requires_an_attempt() -> None:
    with pytest.raises(ValidationError, match="attempts"):
        _output(attempts=0)


def test_failed_output_requires_error_details() -> None:
    with pytest.raises(ValidationError, match="error_details"):
        _failed_output(error_details=None)


def test_failed_output_cannot_be_approved() -> None:
    with pytest.raises(ValidationError, match="Failed row"):
        _failed_output(approval_status=ApprovalStatus.Approved)


def test_flagged_output_requires_findings_and_manual_review() -> None:
    output = _output(
        guardrail_status=GuardrailStatus.Flagged,
        guardrail_findings=[_finding()],
        approval_required=True,
        manual_review_reasons=["Guardrail flagged: Refund or Compensation Promise"],
    )
    assert output.approval_required is True


def test_flagged_output_without_findings_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Flagged exactly"):
        _output(
            guardrail_status=GuardrailStatus.Flagged,
            approval_required=True,
            manual_review_reasons=["x"],
        )


def test_passed_output_with_findings_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Flagged exactly"):
        _output(guardrail_findings=[_finding()])


def test_flagged_output_must_require_approval() -> None:
    with pytest.raises(ValidationError, match="approval_required"):
        _output(guardrail_status=GuardrailStatus.Flagged, guardrail_findings=[_finding()])


def test_approval_required_needs_reasons() -> None:
    with pytest.raises(ValidationError, match="manual_review_reasons"):
        _output(approval_required=True)


def test_published_output_requires_approval_and_date() -> None:
    output = _output(
        approval_status=ApprovalStatus.Approved,
        publishing_status=PublishingStatus.Published,
        published_at=_NOW,
    )
    assert output.published_at == _NOW
    with pytest.raises(ValidationError, match="published_at is required"):
        _output(
            approval_status=ApprovalStatus.Approved,
            publishing_status=PublishingStatus.Published,
        )


@pytest.mark.parametrize("approval", [ApprovalStatus.Pending, ApprovalStatus.Rejected])
def test_only_approved_output_can_be_published(approval: ApprovalStatus) -> None:
    with pytest.raises(ValidationError, match="only an Approved"):
        _output(
            approval_status=approval,
            publishing_status=PublishingStatus.Published,
            published_at=_NOW,
        )


def test_published_at_must_be_empty_unless_published() -> None:
    with pytest.raises(ValidationError, match="published_at must be empty"):
        _output(published_at=_NOW)


def test_publishing_failure_requires_error_details() -> None:
    with pytest.raises(ValidationError, match="error_details is required when publishing"):
        _output(approval_status=ApprovalStatus.Approved, publishing_status=PublishingStatus.Failed)
    output = _output(
        approval_status=ApprovalStatus.Approved,
        publishing_status=PublishingStatus.Failed,
        error_details="Mock GBP publisher: simulated failure",
    )
    assert output.publishing_status == PublishingStatus.Failed


def test_rejected_output_cannot_fail_publishing() -> None:
    with pytest.raises(ValidationError, match="only an Approved"):
        _output(
            approval_status=ApprovalStatus.Rejected,
            publishing_status=PublishingStatus.Failed,
            error_details="x",
        )


def test_output_round_trips_through_json() -> None:
    output = _output(
        guardrail_status=GuardrailStatus.Flagged,
        guardrail_findings=[_finding()],
        approval_required=True,
        manual_review_reasons=["Guardrail flagged"],
    )
    assert ResponseOutput.model_validate_json(output.model_dump_json()) == output


# --- BrandVoice overrides (Step 2) ----------------------------------------------


def test_brand_voice_overrides_default_to_none_and_fall_back_to_global() -> None:
    voice = BrandVoice(brand_name="ABC Cafe")
    assert voice.similarity_threshold is None
    assert voice.auto_approve_positive is None
    assert voice.resolve_similarity_threshold(0.85) == 0.85
    assert voice.resolve_auto_approve_positive(False) is False
    assert voice.resolve_auto_approve_positive(True) is True


def test_brand_voice_fallback_uses_global_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RESPONSE_SIMILARITY_THRESHOLD", "0.9")
    monkeypatch.setenv("RESPONSE_AUTO_APPROVE_POSITIVE", "true")
    settings = Settings()
    voice = BrandVoice(brand_name="ABC Cafe")
    assert voice.resolve_similarity_threshold(settings.response_similarity_threshold) == 0.9
    assert voice.resolve_auto_approve_positive(settings.response_auto_approve_positive) is True


def test_brand_voice_explicit_overrides_win_over_global() -> None:
    voice = BrandVoice(
        brand_name="ABC Cafe", similarity_threshold=0.75, auto_approve_positive=False
    )
    assert voice.resolve_similarity_threshold(0.85) == 0.75
    assert voice.resolve_auto_approve_positive(True) is False


def test_brand_voice_accepts_threshold_upper_bound() -> None:
    assert BrandVoice(brand_name="ABC Cafe", similarity_threshold=1.0).similarity_threshold == 1.0


@pytest.mark.parametrize("threshold", [0.0, -0.2, 1.01])
def test_brand_voice_rejects_invalid_threshold(threshold: float) -> None:
    with pytest.raises(ValidationError, match="similarity_threshold"):
        BrandVoice(brand_name="ABC Cafe", similarity_threshold=threshold)


# --- StoredResponse / SimilarityHit (Step 2) ------------------------------------


def _stored_payload(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "response_id": "6f1c2b0e-3d0a-4c1e-9b8f-2a7d5e4c3b21",
        "review_id": "R201",
        "brand_name": "ABC Cafe",
        "business_name": "ABC Cafe - Anna Nagar",
        "gbp_location_id": "locations/123",
        "approval_status": "Pending",
        "generated_response": "Our team will be delighted to hear your appreciation!",
        "response_language": "English",
        "created_at": "2026-12-08T10:30:00+00:00",
    }
    data.update(overrides)
    return data


def test_stored_response_parses_qdrant_json_payload() -> None:
    stored = StoredResponse.model_validate(_stored_payload())
    assert stored.approval_status == ApprovalStatus.Pending
    assert StoredResponse.model_validate(stored.model_dump(mode="json")) == stored


@pytest.mark.parametrize(
    "overrides",
    [
        {"response_id": "not-a-uuid"},
        {"brand_name": ""},
        {"approval_status": "Published"},
        {"generated_response": ""},
        {"created_at": "2026-12-08T10:30:00"},
        {"unexpected": "field"},
    ],
    ids=["bad-uuid", "blank-brand", "bad-status", "blank-response", "naive-datetime", "extra"],
)
def test_stored_response_rejects_invalid_payload(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        StoredResponse.model_validate(_stored_payload(**overrides))


def test_stored_response_allows_missing_location() -> None:
    stored = StoredResponse.model_validate(_stored_payload(gbp_location_id=None))
    assert stored.gbp_location_id is None


@pytest.mark.parametrize("similarity", [-0.01, 1.01])
def test_similarity_hit_rejects_out_of_range(similarity: float) -> None:
    with pytest.raises(ValidationError):
        SimilarityHit(
            response=StoredResponse.model_validate(_stored_payload()), similarity=similarity
        )
