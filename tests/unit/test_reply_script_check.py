import pytest

from core.guardrails import check_reply, check_reply_script
from core.schemas import GuardrailCategory
from core.validation.scripts import expected_script, script_counts, script_of

TAMIL_REVIEW = "சாப்பாடு குளிர்ந்து இருந்தது, சேவை மெதுவாக இருந்தது"
TAMIL_WITH_BENGALI = "உங்கள் அனுபவத்தை நாங்கள் மிகவும் গুরুত্বவுடன் பரிசீலிக்கிறோம்."


def test_tamil_reply_with_bengali_letters_is_flagged() -> None:
    finding = check_reply_script(TAMIL_WITH_BENGALI, reply_language="ta", review_text=TAMIL_REVIEW)

    assert finding is not None
    assert finding.category == GuardrailCategory.UnexpectedScript
    assert finding.source == "rule"
    assert "BENGALI" in finding.reason
    assert "'ta' (TAMIL)" in finding.reason
    assert "গুরুত্ব" in finding.reason


def test_english_reply_with_bengali_letters_is_flagged() -> None:
    finding = check_reply_script(
        "We value your feedback গুরুত্ব and hope to see you again.",
        reply_language="en",
        review_text="Food was cold.",
    )

    assert finding is not None
    assert "BENGALI" in finding.reason


@pytest.mark.parametrize("other", ["Привет", "مرحبا", "你好", "ಧನ್ಯವಾದ"])
def test_any_unrelated_script_is_flagged_not_only_bengali(other: str) -> None:
    finding = check_reply_script(
        f"Thank you for visiting ABC Cafe {other}!", reply_language="en", review_text="Nice."
    )

    assert finding is not None


@pytest.mark.parametrize(
    ("reply", "language"),
    [
        # Tamil with an English business name.
        ("ABC Cafe - Anna Nagar குழுவின் சார்பாக நன்றி!", "ta"),
        # English with numbers, punctuation, currency and emoji.
        ("Thanks, Priya! Table #12, ₹450 bill & 5★ rating — see you at 7:30 pm 🙂", "en"),
        ("Café crème was a hit; naïve résumé-style menus aside, thank you!", "en"),
        # Valid single-script replies.
        ("உங்கள் அன்பான வார்த்தைகளுக்கு நன்றி.", "ta"),
        ("आपके प्यारे शब्दों के लिए धन्यवाद।", "hi"),
        ("আপনার মতামতের জন্য ধন্যবাদ।", "bn"),
    ],
)
def test_expected_text_is_allowed(reply: str, language: str) -> None:
    assert check_reply_script(reply, reply_language=language, review_text="Good") is None


def test_script_used_by_the_customer_is_allowed() -> None:
    review = "Biryani super, but பில் too high"
    reply = "Thank you! We have shared your note about the பில் with our team."

    assert check_reply_script(reply, reply_language="en", review_text=review) is None


def test_unknown_language_uses_dominant_script() -> None:
    assert (
        check_reply_script(TAMIL_WITH_BENGALI, reply_language=None, review_text="Good")
        is not None
    )
    assert check_reply_script("Muy bien, gracias.", reply_language=None, review_text="x") is None


def test_text_without_letters_is_allowed() -> None:
    assert check_reply_script("🙂 5/5 !!!", reply_language="ta", review_text="x") is None


def test_check_reply_includes_script_finding_only_with_mixing() -> None:
    mixed = check_reply(TAMIL_WITH_BENGALI, review_text=TAMIL_REVIEW, reply_language="ta")
    clean = check_reply(
        "உங்கள் அன்பான வார்த்தைகளுக்கு நன்றி.", review_text=TAMIL_REVIEW, reply_language="ta"
    )

    assert [f.category for f in mixed] == [GuardrailCategory.UnexpectedScript]
    assert clean == []


@pytest.mark.parametrize(
    ("language", "script"),
    [
        ("ta", "TAMIL"),
        ("TA-IN", "TAMIL"),
        ("Tamil", "TAMIL"),
        ("en", "LATIN"),
        ("hi", "DEVANAGARI"),
        ("bn", "BENGALI"),
        ("xx", None),
        (None, None),
        ("", None),
    ],
)
def test_expected_script(language: str | None, script: str | None) -> None:
    assert expected_script(language) == script


def test_script_of_ignores_non_letters() -> None:
    assert script_of("த") == "TAMIL"
    assert script_of("A") == "LATIN"
    for char in "5,₹🙂 ":
        assert script_of(char) is None
    assert script_counts("ABC கடை") == {"LATIN": 3, "TAMIL": 2}


def test_english_reply_with_tamil_letters_is_flagged() -> None:
    finding = check_reply_script(
        "Thank you for visiting, நன்றி!", reply_language="en", review_text="Great food."
    )

    assert finding is not None
    assert "'en' (LATIN)" in finding.reason
    assert "TAMIL" in finding.reason
