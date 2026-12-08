"""Unicode writing-script helpers (pure Python, standard library only).

A letter's script is the first word of its Unicode name ("TAMIL LETTER KA" -> "TAMIL",
"BENGALI LETTER GA" -> "BENGALI"), so any script is recognised, not a hardcoded few.
Digits, punctuation, symbols, emoji and combining marks have no script here.
"""

import unicodedata
from collections import Counter

LATIN = "LATIN"

# Expected script per ISO 639-1 reply language. Unlisted languages have no expectation.
_LANGUAGE_SCRIPTS: dict[str, str] = {
    **dict.fromkeys(("en", "fr", "de", "es", "it", "pt", "nl", "id", "ms", "sw"), LATIN),
    "ta": "TAMIL",
    "hi": "DEVANAGARI",
    "mr": "DEVANAGARI",
    "ne": "DEVANAGARI",
    "bn": "BENGALI",
    "as": "BENGALI",
    "te": "TELUGU",
    "kn": "KANNADA",
    "ml": "MALAYALAM",
    "gu": "GUJARATI",
    "pa": "GURMUKHI",
    "or": "ORIYA",
    "ur": "ARABIC",
    "ar": "ARABIC",
}
# The model is asked for ISO codes but may answer with an English language name.
_LANGUAGE_NAMES: dict[str, str] = {
    "english": "en",
    "tamil": "ta",
    "hindi": "hi",
    "bengali": "bn",
    "bangla": "bn",
    "telugu": "te",
    "kannada": "kn",
    "malayalam": "ml",
    "marathi": "mr",
    "gujarati": "gu",
    "punjabi": "pa",
    "urdu": "ur",
}


def script_of(char: str) -> str | None:
    """Unicode script of a letter, or None for non-letters and unnamed code points."""
    if not unicodedata.category(char).startswith("L"):
        return None
    name = unicodedata.name(char, "")
    return name.split(" ", 1)[0] if name else None


def script_counts(text: str) -> Counter[str]:
    """Letter count per script."""
    return Counter(script for char in text if (script := script_of(char)) is not None)


def expected_script(language: str | None) -> str | None:
    """Script a reply in `language` should use ("ta" / "ta-IN" / "Tamil" -> "TAMIL")."""
    if not language:
        return None
    code = language.strip().lower().replace("_", "-").split("-", 1)[0]
    code = _LANGUAGE_NAMES.get(code, code)
    return _LANGUAGE_SCRIPTS.get(code)
