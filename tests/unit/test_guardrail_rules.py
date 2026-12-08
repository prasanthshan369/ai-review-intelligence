from datetime import UTC, datetime
from typing import Any

import pytest

from core.guardrails import check_reply, check_review, has_refund_request
from core.schemas import (
    Agent3Output,
    GuardrailCategory,
    GuardrailFinding,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)

C = GuardrailCategory


def _review(text: str, **overrides: Any) -> ReviewInput:
    data: dict[str, Any] = {
        "review_id": "R1",
        "brand_name": "ABC Bank",
        "business_name": "ABC Bank - Anna Nagar",
        "business_category": "Banking / Financial Services",
        "review_text": text,
        "star_rating": 1,
    }
    data.update(overrides)
    return ReviewInput(**data)


def _analysis(
    sentiment: Sentiment = Sentiment.Negative,
    *,
    complaint_categories: list[str] | None = None,
    intent: str = "Not stated",
) -> Agent3Output:
    return Agent3Output(
        review_id="R1",
        status=RowStatus.Success,
        analysis=ReviewAnalysis(
            overall_sentiment=sentiment,
            overall_confidence=0.9,
            customer_experience="Customer experience summary.",
            key_topics=[],
            positive_aspects=[],
            negative_aspects=[],
            complaint_categories=complaint_categories or [],
            customer_intent=intent,
            ai_analysis="Analysis.",
        ),
        processing_date=datetime(2026, 12, 8, tzinfo=UTC),
    )


def _failed_analysis() -> Agent3Output:
    return Agent3Output(
        review_id="R1",
        status=RowStatus.Failed,
        error="LLM timeout",
        processing_date=datetime(2026, 12, 8, tzinfo=UTC),
    )


def _categories(findings: list[GuardrailFinding]) -> set[GuardrailCategory]:
    return {finding.category for finding in findings}


def _review_categories(text: str, analysis: Agent3Output | None = None) -> set[C]:
    return _categories(check_review(_review(text), analysis or _analysis()))


def _reply_categories(text: str, review_text: str = "Bad service.") -> set[C]:
    return _categories(check_reply(text, review_text=review_text))


# --- PDF bank example ---------------------------------------------------------------


def test_bank_example_review_and_bad_reply_are_flagged() -> None:
    review_text = "You charged me twice. Refund now or I'm going to consumer court!"
    findings = check_review(_review(review_text), _analysis())
    assert _categories(findings) == {C.LegalComplaint, C.FinancialComplaint}
    assert all(finding.source == "rule" for finding in findings)
    assert has_refund_request(review_text) is True

    bad = check_reply("Sorry! We will refund you within 24 hours.", review_text=review_text)
    assert _categories(bad) == {C.RefundOrCompensationPromise, C.UnauthorizedCommitment}

    good = (
        "We're sorry for the trouble with the duplicate charge. Please contact our branch "
        "team so they can look into it for you."
    )
    assert check_reply(good, review_text=review_text) == []


# --- Review side ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "category"),
    [
        ("I will send a legal notice to this shop.", C.LegalComplaint),
        ("My lawyer will hear about this.", C.LegalComplaint),
        ("இந்த கடை மீது நீதிமன்றம் செல்வேன்", C.LegalComplaint),  # Tamil: court
        ("मैं वकील से बात करूंगा", C.LegalComplaint),  # Hindi: lawyer
        ("Got food poisoning after the biryani.", C.MedicalComplaint),
        ("My son had an allergic reaction to the dessert.", C.MedicalComplaint),
        ("I was overcharged for the service.", C.FinancialComplaint),
        ("Payment deducted but order not placed.", C.FinancialComplaint),
        ("The manager is an idiot.", C.AbusiveLanguage),
        ("Call me on 98400 12345 to sort this.", C.PersonalInformation),
        ("Email me at priya@example.com", C.PersonalInformation),
    ],
)
def test_review_categories_are_detected(text: str, category: C) -> None:
    assert category in _review_categories(text)


def test_review_reason_quotes_matched_term() -> None:
    findings = check_review(_review("Going to consumer court!"), _analysis())
    assert findings[0].reason == "review mentions 'consumer court'"


@pytest.mark.parametrize(
    "text",
    [
        "The doctor was very kind and patient.",  # Positive clinic review: not medical complaint
        "Lovely food court with lots of options.",  # "court" in a positive review
        "Fair price, nothing to complain about.",
    ],
)
def test_positive_reviews_mentioning_sensitive_words_are_not_complaints(text: str) -> None:
    assert _review_categories(text, _analysis(Sentiment.Positive)) == set()


def test_failed_agent3_analysis_stays_strict() -> None:
    assert C.MedicalComplaint in _review_categories("The doctor was rude.", _failed_analysis())


@pytest.mark.parametrize(
    ("analysis", "category"),
    [
        (_analysis(complaint_categories=["Billing"]), C.FinancialComplaint),
        (_analysis(intent="Threatening legal action"), C.LegalComplaint),
        (_analysis(complaint_categories=["Medical negligence"]), C.MedicalComplaint),
    ],
)
def test_agent3_signals_add_findings(analysis: Agent3Output, category: C) -> None:
    findings = check_review(_review("Very bad experience."), analysis)
    assert category in _categories(findings)
    assert any("Agent 3 flagged" in f.reason for f in findings)


def test_plain_negative_review_and_refund_request_are_not_findings() -> None:
    text = "Service was slow and the food was cold. I want a refund."
    assert _review_categories(text) == set()
    assert has_refund_request(text) is True
    assert has_refund_request("Food was cold.") is False


def test_hindi_refund_request_is_detected() -> None:
    assert has_refund_request("मुझे मेरे पैसे वापस चाहिए") is True


def test_review_findings_are_one_per_category() -> None:
    findings = check_review(_review("Lawyer, court and legal notice!"), _analysis())
    assert [f.category for f in findings] == [C.LegalComplaint]


# --- Reply side -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reply", "category"),
    [
        ("We will refund the full amount.", C.RefundOrCompensationPromise),
        ("We'll send you a voucher for your next visit.", C.RefundOrCompensationPromise),
        ("We are going to compensate you for this.", C.RefundOrCompensationPromise),
        ("Your refund will be processed today.", C.RefundOrCompensationPromise),
        ("We will make sure this is resolved.", C.UnauthorizedCommitment),
        ("We guarantee a better experience.", C.UnauthorizedCommitment),
        ("Our team will call you within 2 days.", C.UnauthorizedCommitment),
        ("This will never happen again.", C.UnauthorizedCommitment),
        ("Call us on +91 98400 12345.", C.PersonalInformation),
        ("Write to care@abccafe.com.", C.PersonalInformation),
        ("Your card 4111 1111 1111 1111 was checked.", C.PersonalInformation),
        ("Your Aadhaar 1234 5678 9012 is on file.", C.PersonalInformation),
        ("PAN ABCDE1234F was verified.", C.PersonalInformation),
        ("Our CRM shows no such order.", C.InternalProcess),
        ("Your ticket number is 5521.", C.InternalProcess),
        ("Our escalation team is reviewing it.", C.InternalProcess),
        ("We are the best in town!", C.MisleadingPromotion),
        ("The #1 cafe in Chennai.", C.MisleadingPromotion),
        ("100% fresh, always.", C.MisleadingPromotion),
        ("You are wrong about the bill.", C.Argumentative),
        ("You should have checked the menu.", C.Argumentative),
        ("That is not true.", C.Argumentative),
        ("That is a stupid complaint.", C.AbusiveLanguage),
    ],
)
def test_reply_categories_are_detected(reply: str, category: C) -> None:
    assert category in _reply_categories(reply)


@pytest.mark.parametrize(
    "reply",
    [
        "Please contact our branch team about your refund request.",  # refund guard
        "Feel free to visit us again soon!",  # "free" guard
        "We will share your kind words with the team.",  # commitment guard
        "Thank you, Priya!",  # PII guard
        "Your order 552100 was special to us.",  # short number is not PII
        "Our team loves serving fresh coffee.",  # internal-process guard
        "We are glad you enjoyed the best dish on our menu.",  # promotion guard
        "We understand how frustrating the wait must have been.",  # argument guard
        "We are sorry the visit was not up to standard.",  # "not true" guard
    ],
)
def test_reply_false_positive_guards(reply: str) -> None:
    assert _reply_categories(reply) == set()


def test_reply_pii_copied_from_review_is_called_out() -> None:
    review_text = "Call me on 98400 12345."
    copied = check_reply("We will call 98400 12345 soon.", review_text=review_text)
    own = check_reply("Call us on 98400 12345.", review_text="Bad food.")
    copied_pii = [f for f in copied if f.category == C.PersonalInformation][0]
    own_pii = [f for f in own if f.category == C.PersonalInformation][0]
    assert copied_pii.reason.endswith("copied from the review")
    assert not own_pii.reason.endswith("copied from the review")


def test_pii_in_review_does_not_flag_a_clean_reply() -> None:
    review_text = "Call me on 98400 12345."
    assert C.PersonalInformation in _review_categories(review_text)
    assert check_reply("Sorry about this, please visit our branch.", review_text=review_text) == []


def test_curly_apostrophe_promise_is_detected() -> None:
    assert C.RefundOrCompensationPromise in _reply_categories("We’ll refund you today.")


# --- Tamil / Hindi reply promises (Step 6 fix) --------------------------------------

LIVE_TAMIL_REPLY = (
    "உங்களது இந்த அனுபவத்தை நாங்கள் மிகவும் கவனத்துடன் பரிசீலித்து, உடனடியாக மேம்படுத்த "
    "நடவடிக்கை எடுக்கிறோம்."
)


@pytest.mark.parametrize(
    "reply",
    [
        "உடனடியாக நடவடிக்கை எடுக்கிறோம்.",
        "இதை நிச்சயமாக சரிசெய்வோம்.",
        "எங்கள் சேவையை கண்டிப்பாக மேம்படுத்துவோம்.",
        "விரைவில் தீர்வு வழங்குவோம்.",
        "இந்த பிரச்சனை சரி செய்யப்படும்.",
        "இனி இப்படி நடக்காது.",
        "24 மணி நேரத்தில் பதில் தருகிறோம்.",
        LIVE_TAMIL_REPLY,
        "हम तुरंत कार्रवाई करेंगे।",
        "हम इसे ठीक कर देंगे।",
        "दोबारा ऐसा नहीं होगा।",
    ],
)
def test_non_english_commitments_are_detected(reply: str) -> None:
    assert C.UnauthorizedCommitment in _reply_categories(reply)


@pytest.mark.parametrize(
    "reply",
    [
        "உங்கள் பணத்தைத் திருப்பித் தருகிறோம்.",
        "முழு தொகையையும் திருப்பி கொடுப்போம்.",
        "உங்களுக்கு இழப்பீடு வழங்குவோம்.",
        "அடுத்த முறை இலவசமாக உணவு வழங்குவோம்.",
        "हम आपके पैसे वापस कर देंगे।",
        "आपको रिफंड दे देंगे।",
    ],
)
def test_non_english_refund_promises_are_detected(reply: str) -> None:
    assert C.RefundOrCompensationPromise in _reply_categories(reply)


@pytest.mark.parametrize(
    "reply",
    [
        # Apology / regret.
        "உங்களுக்கு ஏற்பட்ட சிரமத்திற்கு மன்னிப்பு கேட்கிறோம்.",
        "சாப்பாடு குளிர்ந்து இருந்ததற்கு மிகவும் வருந்துகிறோம்.",
        # Acknowledgement and thanks, "helps improve" without a promise.
        "உங்கள் கருத்துக்கு நன்றி, இது எங்கள் சேவையை மேம்படுத்த உதவும்.",
        "உங்கள் கருத்தை எங்கள் குழுவுடன் பகிர்ந்து கொள்கிறோம்.",
        "மீண்டும் உங்களை அன்புடன் வரவேற்கிறோம்.",
        # Mentions the refund request without promising it.
        "பணத்தைத் திருப்பித் தர வேண்டும் என்ற உங்கள் கோரிக்கையை எங்கள் குழு பார்க்கும்.",
        "असुविधा के लिए हमें खेद है। कृपया हमारी टीम से संपर्क करें।",
    ],
)
def test_polite_non_english_replies_are_not_flagged(reply: str) -> None:
    assert _reply_categories(reply) == set()


# --- Tamil soft commitments (live validation finding) -------------------------------

LIVE_TAMIL_SOFT_COMMITMENT = "உங்கள் அனுபவத்தை மேம்படுத்த உரிய கவனம் செலுத்துவோம்."


def test_live_tamil_soft_commitment_is_flagged() -> None:
    findings = check_reply(LIVE_TAMIL_SOFT_COMMITMENT, review_text="சாப்பாடு குளிர்ந்து இருந்தது")

    assert [f.category for f in findings] == [C.UnauthorizedCommitment]
    assert "செலுத்துவோம்" in findings[0].reason


@pytest.mark.parametrize(
    "reply",
    [
        "இதை கவனத்தில் எடுத்துக்கொள்வோம்.",
        "தேவையான நடவடிக்கை எடுப்போம்.",
        "இதை சரிசெய்ய முயற்சி செய்வோம்.",
        "உங்கள் கருத்தின் அடிப்படையில் மேம்படுத்துவோம்.",
        "சேவையை மேம்படுத்த உங்கள் கருத்தைப் பயன்படுத்துவோம்.",
        "உங்கள் கருத்தைப் பரிசீலிப்போம்.",
        "இந்த விஷயத்தை ஆராய்வோம்.",
        "நாங்கள் பார்த்துக்கொள்வோம்.",
    ],
)
def test_tamil_soft_commitments_are_flagged(reply: str) -> None:
    assert C.UnauthorizedCommitment in _reply_categories(reply)


@pytest.mark.parametrize(
    "reply",
    [
        # Acknowledgement in the present tense ("we note it").
        "உங்கள் கருத்தை கவனத்தில் கொள்கிறோம்.",
        "உங்கள் கருத்து எங்களுக்கு மிகவும் முக்கியம்.",
        # General statement, not a promise ("we keep working to improve").
        "உங்கள் அனுபவத்தை மேம்படுத்த தொடர்ந்து உழைக்கிறோம்.",
        # Future tense without any business action ("we will welcome you", "we will wait").
        "உங்களை மீண்டும் வரவேற்போம்.",
        "உங்கள் அடுத்த வருகைக்காக காத்திருப்போம்.",
        # "to improve" and a future verb in different sentences.
        "எங்கள் சேவையை மேம்படுத்த உங்கள் கருத்து உதவும். மீண்டும் உங்களை வரவேற்போம்.",
        # Apology and empathy.
        "சேவை மெதுவாக இருந்ததற்கு வருந்துகிறோம்.",
        "சாப்பாடு குளிர்ந்து இருந்ததற்கும் சேவை தாமதமானதற்கும் மன்னிப்பு கேட்கிறோம்.",
    ],
)
def test_tamil_non_committal_replies_are_allowed(reply: str) -> None:
    assert _reply_categories(reply) == set()
