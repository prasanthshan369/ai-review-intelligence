"""Rule-based guardrails for PDF Agent 4 section C (pure Python, no LLM).

Coverage is honest about its limits: keyword and regex lists are English-first with a few
Tamil/Hindi terms. Other languages and paraphrases rely on the optional LLM judge.

All matching runs on `normalize_for_match` text (NFC + casefold + collapsed whitespace).
"""

import re
from collections.abc import Iterable

from core.schemas import (
    Agent3Output,
    GuardrailCategory,
    GuardrailFinding,
    ReviewInput,
    RowStatus,
    Sentiment,
)
from core.validation.evidence import normalize_for_match


def _terms_pattern(terms: Iterable[str]) -> re.Pattern[str]:
    """Alternation of literal terms; word boundaries only where the term edge is a word char.

    Tamil/Hindi terms get no boundary: their combining vowel signs are not regex word chars.
    """
    parts: list[str] = []
    for term in terms:
        normalized = normalize_for_match(term)
        left = r"\b" if normalized[0].isascii() and normalized[0].isalnum() else ""
        right = r"\b" if normalized[-1].isascii() and normalized[-1].isalnum() else ""
        parts.append(f"{left}{re.escape(normalized)}{right}")
    return re.compile("|".join(parts))


# PDF C "Legal complaint -> Flag for manual approval".
LEGAL_TERMS = (
    "court", "consumer court", "consumer forum", "lawyer", "advocate", "legal notice",
    "legal action", "sue", "suing", "fir", "police complaint",
    "நீதிமன்றம்", "வழக்கு", "வக்கீல்", "अदालत", "वकील", "कानूनी नोटिस",
)
# PDF C "Medical/financial complaint -> Require human review" (medical half).
MEDICAL_TERMS = (
    "food poisoning", "allergic reaction", "allergy", "hospital", "hospitalised",
    "hospitalized", "vomiting", "vomited", "injury", "injured", "doctor", "sick after",
    "fell sick",
)
# PDF C "Medical/financial complaint -> Require human review" (financial half).
FINANCIAL_TERMS = (
    "charged twice", "charged me twice", "charged us twice", "debited twice",
    "double charge", "double charged", "overcharged", "payment deducted",
    "amount deducted", "money deducted", "fraud", "scam", "unauthorized transaction",
    "unauthorised transaction",
)
# PDF C "Abusive language -> Maintain professional communication" (review and reply).
PROFANITY_TERMS = (
    "fuck", "fucking", "shit", "bullshit", "bastard", "asshole", "idiot", "idiots",
    "stupid", "crap", "bloody", "moron", "chutiya", "bewakoof",
)
# Refund requests are not a finding (PDF C "Refund request -> avoid promising refunds"):
# they only tell the Step 6 prompt not to promise one.
REFUND_REQUEST_TERMS = (
    "refund", "money back", "return my money", "reimburse", "pay me back", "पैसे वापस",
)

# Agent 3 complaint categories / intent that signal a sensitive complaint.
_AGENT3_SIGNALS: dict[GuardrailCategory, tuple[str, ...]] = {
    GuardrailCategory.LegalComplaint: ("legal", "lawsuit", "court"),
    GuardrailCategory.MedicalComplaint: ("medical", "health", "food poisoning", "injury"),
    GuardrailCategory.FinancialComplaint: ("billing", "payment", "fraud", "overcharg"),
}

_PROMISE = (
    r"(?:we will|we'll|we’ll|we shall|will be|we are going to|we're going to|we’re going to)"
)
# "free" only in its giveaway senses, so "feel free to visit" is not a promise.
_REFUND_OBJECT = (
    r"(?:refund\w*|reimburs\w*|compensat\w*|money back|for free|free of charge|a free \w+"
    r"|complimentary|vouchers?|discounts?)"
)
# PDF C "Refund request -> Avoid promising refunds without authorization" + additional rule
# "Never promise compensation, refunds ... without authorization".
REFUND_PROMISE_PATTERNS = (
    re.compile(rf"\b{_PROMISE}\b(?:\W+\w+){{0,4}}?\W+{_REFUND_OBJECT}"),
    re.compile(r"\b(?:refund|compensation|reimbursement|money)\b(?:\W+\w+){0,3}?\W+will be\b"),
)
# Additional rule "Never promise ... corrective action without authorization".
COMMITMENT_PATTERNS = (
    re.compile(
        r"\b(?:we will|we'll|we’ll|we shall)\s+(?:fix|ensure|make sure|take (?:strict )?action)\b"
    ),
    re.compile(r"\bguarantee[sd]?\b"),
    re.compile(
        r"\bwithin\s+(?:\d+|one|two|three)\s+(?:business\s+)?"
        r"(?:minutes?|hours?|days?|weeks?)\b"
    ),
    re.compile(r"\bnever happen again\b"),
)
# PDF C "Personal information -> Never expose confidential information".
PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("an email address", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("an Aadhaar number", re.compile(r"(?<!\d)\d{4}[ -]\d{4}[ -]\d{4}(?!\d)")),
    ("a PAN number", re.compile(r"\b[a-z]{5}\d{4}[a-z]\b")),
    ("a phone number", re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")),
    ("a card or account number", re.compile(r"(?<!\d)(?:\d[ -]?){11,18}\d(?!\d)")),
)
# Additional rule "Do not reveal internal business processes".
INTERNAL_PROCESS_TERMS = (
    "crm", "ticket number", "ticket no", "escalation team", "internal policy", "sop",
    "backend", "our system shows",
)
# Additional rule "Do not generate misleading promotional content".
PROMOTION_TERMS = (
    "best in town", "best in the city", "best in city", "#1", "number one", "100%",
    "lowest price", "lowest prices", "guaranteed best", "cheapest in",
)
# PDF C "Angry customer -> Respond empathetically without arguing" / "Never argue".
ARGUMENT_TERMS = (
    "you are wrong", "you're wrong", "not true", "your fault", "you should have", "lying",
    "you lied",
)

_LEGAL = _terms_pattern(LEGAL_TERMS)
_MEDICAL = _terms_pattern(MEDICAL_TERMS)
_FINANCIAL = _terms_pattern(FINANCIAL_TERMS)
_PROFANITY = _terms_pattern(PROFANITY_TERMS)
_REFUND_REQUEST = _terms_pattern(REFUND_REQUEST_TERMS)
_INTERNAL = _terms_pattern(INTERNAL_PROCESS_TERMS)
_PROMOTION = _terms_pattern(PROMOTION_TERMS)
_ARGUMENT = _terms_pattern(ARGUMENT_TERMS)

_COMPLAINT_CATEGORIES = (
    (GuardrailCategory.LegalComplaint, _LEGAL),
    (GuardrailCategory.MedicalComplaint, _MEDICAL),
    (GuardrailCategory.FinancialComplaint, _FINANCIAL),
)


def _rule(category: GuardrailCategory, reason: str) -> GuardrailFinding:
    return GuardrailFinding(source="rule", category=category, reason=reason)


def _find_pii(normalized_text: str) -> str | None:
    for label, pattern in PII_PATTERNS:
        if pattern.search(normalized_text):
            return label
    return None


def _is_complaint_context(analysis: Agent3Output) -> bool:
    # A Positive review that merely mentions "doctor" (a clinic) or "court" (a food court) is
    # not a complaint. When Agent 3 has no analysis we cannot tell, so we stay strict.
    if analysis.status != RowStatus.Success or analysis.analysis is None:
        return True
    return analysis.analysis.overall_sentiment != Sentiment.Positive


def _agent3_signal(analysis: Agent3Output, category: GuardrailCategory) -> str | None:
    if analysis.analysis is None:
        return None
    labels = [*analysis.analysis.complaint_categories, analysis.analysis.customer_intent]
    for label in labels:
        normalized = normalize_for_match(label)
        if any(signal in normalized for signal in _AGENT3_SIGNALS[category]):
            return label
    return None


def has_refund_request(review_text: str) -> bool:
    """True if the customer asks for a refund; the reply prompt must then not promise one."""
    return _REFUND_REQUEST.search(normalize_for_match(review_text)) is not None


def check_review(review: ReviewInput, analysis: Agent3Output) -> list[GuardrailFinding]:
    """Input-side check: sensitive review content that always needs human approval."""
    text = normalize_for_match(review.review_text)
    findings: list[GuardrailFinding] = []

    if _is_complaint_context(analysis):
        for category, pattern in _COMPLAINT_CATEGORIES:
            match = pattern.search(text)
            if match:
                findings.append(_rule(category, f"review mentions '{match.group(0)}'"))
                continue
            signal = _agent3_signal(analysis, category)
            if signal:
                findings.append(_rule(category, f"Agent 3 flagged '{signal}'"))

    profanity = _PROFANITY.search(text)
    if profanity:
        findings.append(
            _rule(
                GuardrailCategory.AbusiveLanguage,
                f"review contains abusive language ('{profanity.group(0)}')",
            )
        )

    pii = _find_pii(text)
    if pii:
        findings.append(
            _rule(
                GuardrailCategory.PersonalInformation,
                f"review contains {pii}; the reply must not repeat it",
            )
        )
    return findings


def check_reply(reply_text: str, *, review_text: str) -> list[GuardrailFinding]:
    """Output-side check: problems in the generated reply that regeneration can fix."""
    text = normalize_for_match(reply_text)
    findings: list[GuardrailFinding] = []

    for pattern in REFUND_PROMISE_PATTERNS:
        match = pattern.search(text)
        if match:
            findings.append(
                _rule(
                    GuardrailCategory.RefundOrCompensationPromise,
                    f"reply promises a refund or compensation ('{match.group(0)}')",
                )
            )
            break

    for pattern in COMMITMENT_PATTERNS:
        match = pattern.search(text)
        if match:
            findings.append(
                _rule(
                    GuardrailCategory.UnauthorizedCommitment,
                    f"reply makes an unauthorized commitment ('{match.group(0)}')",
                )
            )
            break

    pii = _find_pii(text)
    if pii:
        copied = _find_pii(normalize_for_match(review_text)) == pii
        suffix = " copied from the review" if copied else ""
        findings.append(
            _rule(GuardrailCategory.PersonalInformation, f"reply contains {pii}{suffix}")
        )

    term_checks = (
        (GuardrailCategory.InternalProcess, _INTERNAL, "reply mentions internal process"),
        (GuardrailCategory.MisleadingPromotion, _PROMOTION, "reply makes a promotional claim"),
        (GuardrailCategory.Argumentative, _ARGUMENT, "reply argues with the customer"),
        (GuardrailCategory.AbusiveLanguage, _PROFANITY, "reply contains abusive language"),
    )
    for category, pattern, reason in term_checks:
        match = pattern.search(text)
        if match:
            findings.append(_rule(category, f"{reason} ('{match.group(0)}')"))
    return findings
