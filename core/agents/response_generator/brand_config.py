"""Brand voice configuration loaded from a JSON file (PDF FR 10-11)."""

import json
from collections.abc import Mapping
from pathlib import Path

from pydantic import ValidationError

from core.schemas import BrandVoice


class BrandConfigError(Exception):
    """Raised when a brand voice JSON file is missing, malformed or invalid."""


def _parse_voice(path: Path, brand_name: str, raw: object) -> BrandVoice:
    if not isinstance(raw, dict):
        raise BrandConfigError(f"{path}: brand '{brand_name}' must be a JSON object")
    data = dict(raw)
    # The key is the brand name; brand_name inside the object is optional but must agree.
    configured = data.setdefault("brand_name", brand_name)
    if configured != brand_name:
        raise BrandConfigError(
            f"{path}: brand '{brand_name}' has mismatched brand_name '{configured}'"
        )
    try:
        return BrandVoice.model_validate(data)
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(part) for part in err['loc']) or 'brand'}: {err['msg']}"
            for err in exc.errors()
        )
        raise BrandConfigError(f"{path}: brand '{brand_name}' is invalid: {details}") from exc


def load_brand_voices(path: Path | None) -> dict[str, BrandVoice]:
    """Load `{"Brand Name": {...BrandVoice fields...}}`; `None` means no config file."""
    if path is None:
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise BrandConfigError(f"{path}: cannot read brand config: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise BrandConfigError(f"{path}: invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise BrandConfigError(f"{path}: top level must be an object keyed by brand name")
    return {
        brand_name: _parse_voice(path, brand_name, raw) for brand_name, raw in payload.items()
    }


def voice_for(brand_name: str, voices: Mapping[str, BrandVoice]) -> BrandVoice:
    """Configured voice for the brand, or the default `BrandVoice` (global RESPONSE_* settings)."""
    return voices.get(brand_name) or BrandVoice(brand_name=brand_name)
