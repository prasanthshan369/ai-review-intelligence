"""End-to-end Agent 4 CLI in fake mode (Mock LLM, Mock embedder, Qdrant :memory:)."""

from pathlib import Path

import openpyxl  # type: ignore[import-untyped]
import pytest

import core.config
import scripts.make_response_sample as make_response_sample
import scripts.run_response_excel as run_response_excel
from core.excel import NOTES_SHEET_NAME
from core.schemas import RESPONSE_OUTPUT_COLUMNS, RESPONSE_SHEET_NAME, SHEET1_NAME
from tests.unit.response_helpers import settings

HEADERS = make_response_sample.HEADERS


def _workbook(path: Path, rows: list[list[object]]) -> Path:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(HEADERS)
    for row in rows:
        sheet.append(row)
    workbook.save(path)
    workbook.close()
    return path


def _row(review_id: str, text: str, stars: object = 5) -> list[object]:
    return [
        review_id,
        "locations/anna-nagar",
        "ABC Cafe - Anna Nagar",
        "ABC Cafe",
        "Restaurant / Hotel",
        text,
        stars,
        "Priya",
        "2026-12-07",
    ]


def _sheet_rows(path: Path, sheet: str) -> list[tuple[object, ...]]:
    workbook = openpyxl.load_workbook(path)
    try:
        return list(workbook[sheet].iter_rows(values_only=True))
    finally:
        workbook.close()


def test_fake_mode_end_to_end_with_invalid_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = _workbook(
        tmp_path / "in.xlsx",
        [_row("R201", "Good"), _row("R202", "Excellent"), _row("R203", "Bad", stars=9)],
    )
    output = tmp_path / "out.xlsx"
    agent3 = tmp_path / "agent3.xlsx"

    result = run_response_excel.run_excel(
        source, output, settings=settings(), agent3_output=agent3
    )

    assert result.total == 2 and result.succeeded == 2
    rows = _sheet_rows(output, RESPONSE_SHEET_NAME)
    assert list(rows[0]) == RESPONSE_OUTPUT_COLUMNS
    assert [r[0] for r in rows[1:]] == ["R201", "R202", "R203"]
    assert str(rows[3][10]).startswith("Invalid input row 4:")
    assert len(_sheet_rows(output, NOTES_SHEET_NAME)) == 3
    assert len(_sheet_rows(agent3, SHEET1_NAME)) == 3

    printed = capsys.readouterr().out
    assert "Loaded 2 valid review(s), 1 invalid row(s)." in printed
    assert "total=2, succeeded=2, failed=0" in printed
    # Review text and reply text are never printed.
    assert "Excellent" not in printed
    reply_text = str(rows[1][3])
    assert reply_text not in printed


def test_limit_processes_first_n_valid_reviews(tmp_path: Path) -> None:
    source = _workbook(
        tmp_path / "in.xlsx", [_row("R201", "Good"), _row("R202", "Nice"), _row("R203", "Ok")]
    )
    output = tmp_path / "out.xlsx"
    result = run_response_excel.run_excel(source, output, settings=settings(), limit=2)
    assert [r.review_id for r in result.results] == ["R201", "R202"]
    assert len(_sheet_rows(output, RESPONSE_SHEET_NAME)) == 3


def test_no_valid_reviews_raises(tmp_path: Path) -> None:
    source = _workbook(tmp_path / "in.xlsx", [_row("R201", "Good", stars=0)])
    with pytest.raises(ValueError, match="No valid reviews"):
        run_response_excel.run_excel(source, tmp_path / "out.xlsx", settings=settings())


def test_main_exit_codes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(core.config, "get_settings", lambda: settings(log_level="WARNING"))
    bad = _workbook(tmp_path / "bad.xlsx", [_row("R201", "Good", stars=0)])
    assert run_response_excel.main([str(bad), str(tmp_path / "o.xlsx")]) == 1

    good = _workbook(tmp_path / "good.xlsx", [_row("R201", "Good")])
    broken_config = tmp_path / "brands.json"
    broken_config.write_text("{oops", encoding="utf-8")
    args = [str(good), str(tmp_path / "o.xlsx"), "--brand-config", str(broken_config)]
    assert run_response_excel.main(args) == 1

    assert run_response_excel.main([str(tmp_path / "missing.xlsx"), str(tmp_path / "o.xlsx")]) == 1
    assert run_response_excel.main([str(good), str(tmp_path / "ok.xlsx")]) == 0


def test_sample_workbook_has_pdf_input_columns(tmp_path: Path) -> None:
    target = tmp_path / "sample.xlsx"
    make_response_sample.write_sample(target)
    rows = _sheet_rows(target, "Reviews")
    assert len(HEADERS) == 9
    assert list(rows[0]) == HEADERS
    assert len(rows) == 13
    assert sum(1 for r in rows[1:] if r[1] is None) == 1
