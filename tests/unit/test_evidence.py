from core.schemas import AttributeSentiment, Sentiment
from core.validation import (
    EvidenceCheck,
    EvidenceStatus,
    check_all,
    check_evidence,
    normalize_for_match,
)


def _make_attr(
    *,
    attribute_id: str = "staff_behaviour",
    evidence: str = "Staff were polite",
    sentiment: Sentiment = Sentiment.Positive,
    recommended_improvement_area: str | None = None,
) -> AttributeSentiment:
    return AttributeSentiment(
        attribute_id=attribute_id,
        attribute="Staff Behaviour",
        parent_attribute=None,
        attribute_category="Hospital / Healthcare",
        sentiment=sentiment,
        confidence=0.9,
        customer_feedback="Customer commented on staff.",
        evidence=evidence,
        recommended_improvement_area=recommended_improvement_area,
        is_new=False,
    )


def test_english_exact_match_is_valid() -> None:
    review = "Staff were polite and the clinic was clean."
    result = check_evidence(review, _make_attr(evidence="Staff were polite"))

    assert result == EvidenceCheck(
        attribute_id="staff_behaviour",
        status=EvidenceStatus.Valid,
        reason=None,
    )


def test_tamil_exact_match_is_valid() -> None:
    review = "சாப்பாடு ரொம்ப நல்லா இருந்துச்சு, ஆனா பில் ரொம்ப அதிகம்"
    result = check_evidence(
        review,
        _make_attr(
            attribute_id="pricing",
            evidence="பில் ரொம்ப அதிகம்",
            sentiment=Sentiment.Negative,
            recommended_improvement_area="Review pricing",
        ),
    )

    assert result.status == EvidenceStatus.Valid
    assert result.reason is None


def test_unicode_nfc_and_nfd_same_text_is_valid() -> None:
    # Latin NFD ('e' + combining acute) vs NFC ('é') and Tamil NFD ('ே' + 'ா') vs NFC ('ோ')
    review_nfd = "Great cafe\u0301 and க\u0bc7\u0bbeவில் அருகில் அமைதியான இடம்"
    latin_result = check_evidence(review_nfd, _make_attr(evidence="Great caf\u00e9"))
    tamil_result = check_evidence(
        review_nfd,
        _make_attr(attribute_id="ambience", evidence="க\u0bcbவில் அருகில்"),
    )

    assert latin_result.status == EvidenceStatus.Valid
    assert tamil_result.status == EvidenceStatus.Valid


def test_extra_whitespace_case_and_surrounding_quotes_are_valid() -> None:
    review = "  Staff   Were\n\tVery   POLITE  at reception. "
    result = check_evidence(review, _make_attr(evidence='  "staff were very polite"  '))

    assert result.status == EvidenceStatus.Valid
    assert result.reason is None


def test_fabricated_evidence_is_invalid() -> None:
    review = "Doctor explained everything clearly."
    result = check_evidence(
        review,
        _make_attr(attribute_id="parking", evidence="Parking lot was completely full"),
    )

    assert result.status == EvidenceStatus.Invalid
    assert result.reason == "not found in review"


def test_paraphrase_or_translation_is_invalid_without_fuzzy_matching() -> None:
    tamil_review = "சாப்பாடு ரொம்ப நல்லா இருந்துச்சு, ஆனா பில் ரொம்ப அதிகம்"
    paraphrase_result = check_evidence(
        "The waiting area was dirty.",
        _make_attr(attribute_id="cleanliness", evidence="waiting area was not clean"),
    )
    translation_result = check_evidence(
        tamil_review,
        _make_attr(attribute_id="pricing", evidence="bill was very expensive"),
    )

    assert paraphrase_result.status == EvidenceStatus.Invalid
    assert paraphrase_result.reason == "not found in review"
    assert translation_result.status == EvidenceStatus.Invalid
    assert translation_result.reason == "not found in review"


def test_truncated_evidence_with_ellipsis_is_invalid() -> None:
    review = "Staff were very friendly and helpful during our visit."
    three_dots = check_evidence(review, _make_attr(evidence="Staff were ... helpful"))
    unicode_ellipsis = check_evidence(review, _make_attr(evidence="Staff were…"))

    assert three_dots.status == EvidenceStatus.Invalid
    assert three_dots.reason == "truncated"
    assert unicode_ellipsis.status == EvidenceStatus.Invalid
    assert unicode_ellipsis.reason == "truncated"


def test_verbatim_ellipsis_present_in_review_is_valid() -> None:
    review = "Good food... slow service"
    result = check_evidence(review, _make_attr(evidence="Good food... slow service"))

    assert result.status == EvidenceStatus.Valid
    assert result.reason is None


def test_blank_evidence_built_with_model_construct_is_missing() -> None:
    blank_attr = AttributeSentiment.model_construct(
        attribute_id="staff_behaviour",
        attribute="Staff Behaviour",
        parent_attribute=None,
        attribute_category="Hospital / Healthcare",
        sentiment=Sentiment.Positive,
        confidence=0.8,
        customer_feedback="Good staff.",
        evidence="   ",
        recommended_improvement_area=None,
        is_new=False,
    )
    quotes_only_attr = AttributeSentiment.model_construct(
        attribute_id="cleanliness",
        attribute="Cleanliness",
        parent_attribute=None,
        attribute_category="Hospital / Healthcare",
        sentiment=Sentiment.Negative,
        confidence=0.8,
        customer_feedback="Cleanliness issue.",
        evidence=' " " ',
        recommended_improvement_area="Clean frequently",
        is_new=False,
    )

    assert check_evidence("Staff were polite.", blank_attr).status == EvidenceStatus.Missing
    assert check_evidence("Staff were polite.", quotes_only_attr).status == EvidenceStatus.Missing


def test_check_all_returns_mixed_statuses_without_storing_review_or_evidence_text() -> None:
    review = "Staff were polite, but wait time was long."
    blank_attr = AttributeSentiment.model_construct(
        attribute_id="billing",
        attribute="Billing",
        parent_attribute=None,
        attribute_category="Hospital / Healthcare",
        sentiment=Sentiment.Neutral,
        confidence=0.7,
        customer_feedback="Billing mentioned.",
        evidence="",
        recommended_improvement_area=None,
        is_new=False,
    )
    attrs = [
        _make_attr(attribute_id="staff_behaviour", evidence="Staff were polite"),
        _make_attr(attribute_id="cleanliness", evidence="Room was spotless"),
        blank_attr,
    ]

    checks = check_all(review, attrs)

    assert [c.attribute_id for c in checks] == ["staff_behaviour", "cleanliness", "billing"]
    assert [c.status for c in checks] == [
        EvidenceStatus.Valid,
        EvidenceStatus.Invalid,
        EvidenceStatus.Missing,
    ]
    assert set(EvidenceCheck.model_fields) == {"attribute_id", "status", "reason"}
    assert normalize_for_match("  A\tB\nC ") == "a b c"
