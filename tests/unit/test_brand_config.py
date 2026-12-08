"""Brand voice JSON loader: strict validation and default voice."""

import json
from pathlib import Path

import pytest

from core.agents.response_generator import BrandConfigError, load_brand_voices, voice_for
from core.schemas import BrandVoice


def _write(tmp_path: Path, payload: object) -> Path:
    path = tmp_path / "brands.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def test_valid_file_fills_brand_name_from_key(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        {
            "ABC Cafe": {"tone": "warm", "similarity_threshold": 0.8, "avoid_phrases": ["x"]},
            "ABC Bank": {"brand_name": "ABC Bank", "auto_approve_positive": False},
        },
    )
    voices = load_brand_voices(path)
    assert set(voices) == {"ABC Cafe", "ABC Bank"}
    assert voices["ABC Cafe"].brand_name == "ABC Cafe"
    assert voices["ABC Cafe"].similarity_threshold == 0.8
    assert voices["ABC Bank"].auto_approve_positive is False


def test_no_path_returns_empty() -> None:
    assert load_brand_voices(None) == {}


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(BrandConfigError, match="cannot read"):
        load_brand_voices(tmp_path / "nope.json")


def test_bad_json(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(BrandConfigError, match="invalid JSON"):
        load_brand_voices(path)


def test_top_level_must_be_object(tmp_path: Path) -> None:
    with pytest.raises(BrandConfigError, match="top level"):
        load_brand_voices(_write(tmp_path, [{"brand_name": "ABC Cafe"}]))


def test_unknown_field_names_file_and_brand(tmp_path: Path) -> None:
    path = _write(tmp_path, {"ABC Cafe": {"tone": "warm", "colour": "red"}})
    with pytest.raises(BrandConfigError) as info:
        load_brand_voices(path)
    message = str(info.value)
    assert "ABC Cafe" in message and "colour" in message and str(path) in message


def test_invalid_value(tmp_path: Path) -> None:
    with pytest.raises(BrandConfigError, match="similarity_threshold"):
        load_brand_voices(_write(tmp_path, {"ABC Cafe": {"similarity_threshold": 2}}))


def test_brand_must_be_object(tmp_path: Path) -> None:
    with pytest.raises(BrandConfigError, match="must be a JSON object"):
        load_brand_voices(_write(tmp_path, {"ABC Cafe": "warm"}))


def test_key_brand_mismatch(tmp_path: Path) -> None:
    with pytest.raises(BrandConfigError, match="mismatched brand_name"):
        load_brand_voices(_write(tmp_path, {"ABC Cafe": {"brand_name": "XYZ Cafe"}}))


def test_voice_for_default_and_configured() -> None:
    configured = BrandVoice(brand_name="ABC Cafe", tone="playful")
    voices = {"ABC Cafe": configured}
    assert voice_for("ABC Cafe", voices) is configured
    default = voice_for("Other Brand", voices)
    assert default == BrandVoice(brand_name="Other Brand")


def test_sample_brand_config_is_valid() -> None:
    sample = Path(__file__).resolve().parents[2] / "data" / "samples" / "brand_voices.json"
    voices = load_brand_voices(sample)
    assert voices["ABC Cafe"].similarity_threshold == 0.85
    assert len(voices["ABC Cafe"].response_templates) == 2
    assert "ABC Bank" in voices
