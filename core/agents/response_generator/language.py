"""Advisory reply-language hint from Unicode script (pure Python, no dependency).

The hint only guides the reply prompt; the LLM's `response_language` is the final language.
"""

import re

from core.schemas import BrandVoice

# Unicode blocks of the Indic scripts we can identify with certainty from code points.
_INDIC_SCRIPTS: tuple[tuple[str, int, int], ...] = (
    ("hi", 0x0900, 0x097F),  # Devanagari
    ("bn", 0x0980, 0x09FF),  # Bengali
    ("ta", 0x0B80, 0x0BFF),  # Tamil
    ("te", 0x0C00, 0x0C7F),  # Telugu
    ("kn", 0x0C80, 0x0CFF),  # Kannada
    ("ml", 0x0D00, 0x0D7F),  # Malayalam
)
_LATIN = "latin"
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


def _script_of(char: str) -> str | None:
    code = ord(char)
    for script, start, end in _INDIC_SCRIPTS:
        if start <= code <= end:
            return script
    if char.isascii() and char.isalpha():
        return _LATIN
    # Latin-1 Supplement and Latin Extended-A/B letters (café, naïve).
    if 0x00C0 <= code <= 0x024F and char.isalpha():
        return _LATIN
    return None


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
    counts: dict[str, int] = {}
    for char in text:
        script = _script_of(char)
        if script is not None:
            counts[script] = counts.get(script, 0) + 1
    total = sum(counts.values())
    if total == 0:
        return None
    script, count = max(counts.items(), key=lambda item: item[1])
    if count / total < _DOMINANT_SCRIPT_SHARE:
        return None
    if script == _LATIN:
        return "en" if _is_clearly_english(text) else None
    return script


def resolve_target_language(brand_voice: BrandVoice, hint: str | None) -> str | None:
    """Brand preferred language wins, then the script hint, else None.

    None tells the generator to reply in the review's own language and script (PDF FR 9).
    Latin-script Tamil/Hindi ("Tanglish") cannot be detected by script, so the LLM decides.
    """
    return brand_voice.preferred_language or hint
