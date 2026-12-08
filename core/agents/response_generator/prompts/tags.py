"""Delimiter escaping shared by Agent 4 prompts that embed untrusted text."""

import re

_TAG_PATTERN = re.compile(r"<(/?(?:review|reply)\s*)>", re.IGNORECASE)


def escape_tags(text: str) -> str:
    """Escape literal review/reply tags so untrusted text cannot break the delimiters."""
    return _TAG_PATTERN.sub(r"&lt;\1&gt;", text)
