import re
import subprocess
import sys
from pathlib import Path
from typing import Any, TypeVar

import openpyxl  # type: ignore[import-untyped]
import pytest
from pydantic import BaseModel, SecretStr

import scripts.make_sample_input as make_sample_input
import scripts.make_ui_sample as make_ui_sample
import scripts.run_review_intelligence_excel as run_review_intelligence_excel
from core.config import Settings
from core.excel import read_reviews_excel
from core.llm import LLMRateLimitError
from core.schemas import (
    SHEET1_COLUMNS,
    SHEET1_EXTRA_COLUMNS,
    SHEET1_NAME,
    SHEET2_COLUMNS,
    SHEET2_NAME,
    AttributeAnalysisResult,
    AttributeSentiment,
    BatchAnalysisResponse,
    ReviewAnalysis,
    Sentiment,
)

T = TypeVar("T", bound=BaseModel)


class _SampleFakeLLM:
    def __init__(self, *, fail_substring: str | None = None) -> None:
        self._fail_substring = fail_substring

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        del system_instruction, temperature
        review_match = re.search(r"<review>\n(.*?)\n</review>", prompt, re.DOTALL)
        review_text = review_match.group(1) if review_match else ""

        if self._fail_substring and self._fail_substring in review_text:
            raise LLMRateLimitError("Gemini API error (code=429): RESOURCE_EXHAUSTED")

        if response_model is ReviewAnalysis:
            is_minimal = review_text.strip().lower() == "ok"
            return response_model.model_validate(
                {
                    "overall_sentiment": (
                        Sentiment.Neutral.value if is_minimal else Sentiment.Mixed.value
                    ),
                    "overall_confidence": 0.5 if is_minimal else 0.9,
                    "customer_experience": (
                        "Minimal feedback provided."
                        if is_minimal
                        else "Mixed feedback across service attributes."
                    ),
                    "key_topics": ["general"] if is_minimal else ["service", "pricing"],
                    "positive_aspects": [] if is_minimal else ["positive experience"],
                    "negative_aspects": [] if is_minimal else ["areas to improve"],
                    "complaint_categories": [] if is_minimal else ["Service"],
                    "customer_intent": (
                        "Not stated" if is_minimal else "Share service feedback."
                    ),
                    "ai_analysis": (
                        "Minimal review." if is_minimal else "Detailed two-level review analysis."
                    ),
                }
            )

        if response_model is AttributeAnalysisResult:
            if review_text.strip().lower() == "ok":
                return response_model.model_validate({"attributes": []})

            cat_match = re.search(r"^Business Category:\s*(.+)$", prompt, re.MULTILINE)
            category = cat_match.group(1).strip() if cat_match else "Restaurant / Hotel"
            configured = re.search(
                r"^Configured Attributes \(attribute_id \| name \| parent_id\):\n([^\n]+)",
                prompt,
                re.MULTILINE,
            )
            first_line = configured.group(1) if configured else ""
            parts = [part.strip() for part in first_line.split("|")]
            attr_id, attr_name = parts[0], parts[1]

            attr = AttributeSentiment(
                attribute_id=attr_id,
                attribute=attr_name,
                parent_attribute=None,
                attribute_category=category,
                sentiment=Sentiment.Positive,
                confidence=0.9,
                customer_feedback=f"Customer commented on {attr_name.lower()}.",
                evidence=review_text.strip(),
                recommended_improvement_area=None,
                is_new=False,
            )
            return response_model.model_validate({"attributes": [attr.model_dump()]})

        raise TypeError(f"Unsupported response_model: {response_model.__name__}")


def test_make_sample_input_creates_10_valid_rows(tmp_path: Path) -> None:
    sample_path = tmp_path / "agent3_sample_input.xlsx"
    make_sample_input.build_sample_workbook(sample_path)

    result = read_reviews_excel(sample_path)

    assert result.errors == []
    assert len(result.reviews) == 10
    assert [r.review_id for r in result.reviews] == [f"R{i}" for i in range(101, 111)]
    categories = {r.business_category for r in result.reviews}
    assert categories == {
        "Hospital / Healthcare",
        "Restaurant / Hotel",
        "Retail / Shopping",
        "Banking / Financial Services",
        "Automobile / Service Center",
    }
    by_id = {r.review_id: r for r in result.reviews}
    assert by_id["R102"].star_rating == 5
    assert by_id["R105"].review_text == "ok"


def test_run_excel_with_fake_llm_produces_two_exact_sheets_and_prints_counts(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    input_path = tmp_path / "sample.xlsx"
    output_path = tmp_path / "out.xlsx"
    make_sample_input.build_sample_workbook(input_path)

    settings = Settings(
        gemini_api_key=SecretStr("fake-key"),
        review_intelligence_concurrency=2,
        recurring_min_mentions=2,
        evidence_correction_retries=1,
    )
    batch = run_review_intelligence_excel.run_excel(
        input_path, output_path, _SampleFakeLLM(), settings
    )

    assert isinstance(batch, BatchAnalysisResponse)
    assert batch.total == 10
    assert batch.succeeded == 10
    assert batch.failed == 0
    assert output_path.exists()

    wb = openpyxl.load_workbook(output_path)
    try:
        assert wb.sheetnames == [SHEET1_NAME, SHEET2_NAME]
        ws1 = wb[SHEET1_NAME]
        ws2 = wb[SHEET2_NAME]
        headers = [cell.value for cell in ws1[1]]
        assert headers[:13] == SHEET1_COLUMNS
        assert headers == [*SHEET1_COLUMNS, *SHEET1_EXTRA_COLUMNS]
        assert [cell.value for cell in ws2[1]] == SHEET2_COLUMNS
        assert ws1.max_row == 11  # header + 10 reviews
        assert ws2.max_row == 10  # header + 9 attributed rows ("ok" has 0 attributes)
    finally:
        wb.close()

    stdout = capsys.readouterr().out
    assert "Loaded 10 valid review(s), 0 invalid row(s)." in stdout
    assert "Batch completed: total=10, succeeded=10, failed=0" in stdout
    assert f"Wrote Agent 3 Excel report to {output_path}" in stdout


def test_run_excel_reports_failed_row_and_rejects_empty_workbook(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    input_path = tmp_path / "sample.xlsx"
    output_path = tmp_path / "out_partial.xlsx"
    make_sample_input.build_sample_workbook(input_path)

    settings = Settings(gemini_api_key=SecretStr("fake-key"))
    batch = run_review_intelligence_excel.run_excel(
        input_path,
        output_path,
        _SampleFakeLLM(fail_substring="Digital banking app"),
        settings,
    )
    assert batch.total == 10
    assert batch.succeeded == 9
    assert batch.failed == 1
    stdout = capsys.readouterr().out
    assert "Batch completed: total=10, succeeded=9, failed=1" in stdout
    assert "Failed review_id=R108: LLMRateLimitError:" in stdout

    empty_xlsx = tmp_path / "empty.xlsx"
    wb = openpyxl.Workbook()
    try:
        wb.active.append(make_sample_input.HEADERS)
        wb.save(empty_xlsx)
    finally:
        wb.close()

    with pytest.raises(ValueError, match="No valid reviews to process"):
        run_review_intelligence_excel.run_excel(empty_xlsx, output_path, _SampleFakeLLM(), settings)


def test_main_builds_gemini_client_and_calls_run_excel(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    input_path = tmp_path / "in.xlsx"
    output_path = tmp_path / "out.xlsx"
    captured: dict[str, Any] = {}
    fake_settings = Settings(gemini_api_key=SecretStr("fake-key"), log_level="INFO")
    sentinel_client = object()

    def fake_gemini_client(settings: Settings) -> object:
        captured["client_settings"] = settings
        return sentinel_client

    def fake_run_excel(
        in_path: Path,
        out_path: Path,
        llm: Any,
        settings: Settings,
    ) -> BatchAnalysisResponse:
        captured["run_args"] = (in_path, out_path, llm, settings)
        return BatchAnalysisResponse(
            results=[],
            attribute_importance=[],
            total=0,
            succeeded=0,
            failed=0,
        )

    monkeypatch.setattr(
        sys,
        "argv",
        ["run_review_intelligence_excel.py", str(input_path), str(output_path)],
    )
    monkeypatch.setattr("core.config.get_settings", lambda: fake_settings)
    monkeypatch.setattr("core.llm.GeminiClient", fake_gemini_client)
    monkeypatch.setattr(run_review_intelligence_excel, "run_excel", fake_run_excel)

    exit_code = run_review_intelligence_excel.main()

    assert exit_code == 0
    assert captured["client_settings"] is fake_settings
    assert captured["run_args"] == (input_path, output_path, sentinel_client, fake_settings)


def test_make_ui_sample_runs_directly_from_outside_repo_cwd(tmp_path: Path) -> None:
    script_path = Path(__file__).resolve().parents[2] / "scripts" / "make_ui_sample.py"
    code = (
        "import runpy, sys; "
        f"sys.path.insert(0, {str(script_path.parent)!r}); "
        "ns = runpy.run_path("
        f"{str(script_path)!r}"
        "); "
        "assert len(ns['UI_SAMPLE_ROWS']) == 5"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    out_path = tmp_path / "spice_garden_ui_test.xlsx"
    make_sample_input.build_sample_workbook(out_path, make_ui_sample.UI_SAMPLE_ROWS)
    result = read_reviews_excel(out_path)
    assert result.errors == []
    assert [r.review_id for r in result.reviews] == ["SG1", "SG2", "SG3", "SG4", "SG5"]
