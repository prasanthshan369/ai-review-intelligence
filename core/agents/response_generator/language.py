"""Advisory reply-language hint from Unicode script (pure Python, no dependency).

The hint only guides the reply prompt; the LLM's `response_language` is the final language.
"""

import re

from core.schemas import BrandVoice
from core.validation.scripts import LATIN, script_counts

# Indic scripts that identify one language with certainty from code points.
_SCRIPT_LANGUAGES: dict[str, str] = {
    "DEVANAGARI": "hi",
    "BENGALI": "bn",
    "TAMIL": "ta",
    "TELUGU": "te",
    "KANNADA": "kn",
    "MALAYALAM": "ml",
}
# One script must cover this share of script characters; otherwise the text is mixed.
_DOMINANT_SCRIPT_SHARE = 0.8

# Latin script alone does not mean English: Tanglish/Hinglish is written in Latin letters.
# English needs a high share of common English function words.
_ENGLISH_STOPWORDS = frozenset(
    {
        "a", "an", "the", "and", "but", "or", "is", "was", "were", "are", "be", "been",
        "it", "its", "this", "that", "i", "we", "you", "my", "our", "your", "they",
        "he", "she", "of", "to", "in", "on", "at", "for", "with", "very", "not", "no",
        "so", "too", "had", "have", "has", "will", "would", "there", "here", "me", "us",
        "from", "as", "by", "really", "all", "what",
    }
)  # fmt: skip
_ENGLISH_STOPWORD_RATIO = 0.3
_MIN_ENGLISH_STOPWORDS = 2
# Common romanized Tamil/Hindi words: their presence rules out a confident "en" even when
# English function words are also present ("the food was bahut accha").
_ROMANIZED_INDIC_MARKERS = frozenset(
    {
        "romba", "nalla", "irundhuchu", "irunthuchu", "irukku", "semma", "sapadu",
        "saapadu", "illa", "illai", "konjam", "bahut", "accha", "acha", "achha", "hai",
        "nahi", "nahin", "kya", "bohot", "bhai", "yaar", "kafi", "bilkul", "khana",
    }
)  # fmt: skip
_LATIN_WORD = re.compile(r"[a-z']+")


def _is_clearly_english(text: str) -> bool:
    words = _LATIN_WORD.findall(text.casefold())
    if not words or any(word in _ROMANIZED_INDIC_MARKERS for word in words):
        return False
    stopwords = sum(1 for word in words if word in _ENGLISH_STOPWORDS)
    return (
        stopwords >= _MIN_ENGLISH_STOPWORDS
        and stopwords / len(words) >= _ENGLISH_STOPWORD_RATIO
    )


def detect_language_hint(text: str) -> str | None:
    """Return an ISO 639-1 hint ("ta", "hi", "te", "kn", "ml", "bn", "en") or None.

    Indic scripts are identified from code points. Latin text is "en" only when it is clearly
    English by stopword ratio; Tanglish/Hinglish, very short or mixed-script text gives None.
    """
    counts = script_counts(text)
    total = sum(counts.values())
    if total == 0:
        return None
    script, count = counts.most_common(1)[0]
    if count / total < _DOMINANT_SCRIPT_SHARE:
        return None
    if script == LATIN:
        return "en" if _is_clearly_english(text) else None
    return _SCRIPT_LANGUAGES.get(script)


def resolve_target_language(brand_voice: BrandVoice, hint: str | None) -> str | None:
    """Brand preferred language wins, then the script hint, else None.

    None tells the generator to reply in the review's own language and script (PDF FR 9).
    Latin-script Tamil/Hindi ("Tanglish") cannot be detected by script, so the LLM decides.
    """
    return brand_voice.preferred_language or hint
