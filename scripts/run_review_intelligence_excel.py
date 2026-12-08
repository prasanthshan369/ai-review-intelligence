from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.config import Settings
    from core.llm import StructuredLLM
    from core.schemas import BatchAnalysisResponse


def _ensure_repo_on_path() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Agent 3 batch review intelligence on an Excel input file."
    )
    parser.add_argument("input_path", type=Path, help="Path to the input Excel workbook (.xlsx)")
    parser.add_argument("output_path", type=Path, help="Path for the output Excel workbook (.xlsx)")
    return parser.parse_args()


def run_excel(
    input_path: str | Path,
    output_path: str | Path,
    llm: StructuredLLM,
    settings: Settings,
) -> BatchAnalysisResponse:
    """Read reviews from Excel, run Agent 3 batch analysis, write report, and print counts."""
    _ensure_repo_on_path()

    from core.agents.review_intelligence import build_review_intelligence_graph, run_agent3_batch
    from core.attributes import AttributeCatalog
    from core.excel import read_reviews_excel, write_agent3_excel
    from core.logging_config import configure_logging
    from core.schemas import RowStatus

    configure_logging(settings.log_level)

    read_result = read_reviews_excel(input_path)
    print(
        f"Loaded {len(read_result.reviews)} valid review(s), "
        f"{len(read_result.errors)} invalid row(s)."
    )
    for row_err in read_result.errors:
        print(
            f"  Skipped row {row_err.row_number} "
            f"(review_id={row_err.review_id or '-'}): {row_err.reason}"
        )

    if not read_result.reviews:
        raise ValueError("No valid reviews to process.")

    catalog = AttributeCatalog()
    graph = build_review_intelligence_graph(
        llm,
        max_corrections=settings.evidence_correction_retries,
        supported_languages=settings.review_intelligence_supported_languages,
    )

    batch = asyncio.run(
        run_agent3_batch(
            read_result.reviews,
            catalog,
            graph,
            concurrency=settings.review_intelligence_concurrency,
            recurring_min_mentions=settings.recurring_min_mentions,
        )
    )
    write_agent3_excel(output_path, read_result.reviews, batch)

    print(
        f"Batch completed: total={batch.total}, succeeded={batch.succeeded}, "
        f"failed={batch.failed}, importance_rows={len(batch.attribute_importance)}, "
        f"recurring_positive={len(batch.recurring_positive)}, "
        f"recurring_negative={len(batch.recurring_negative)}"
    )
    for result in batch.results:
        if result.status == RowStatus.Failed:
            print(f"  Failed review_id={result.review_id}: {result.error}")

    print(f"Wrote Agent 3 Excel report to {output_path}")
    return batch


def main() -> int:
    _ensure_repo_on_path()

    from core.config import get_settings
    from core.excel import ExcelFormatError
    from core.llm import GeminiClient, LLMConfigError
    from core.logging_config import configure_logging

    args = _parse_args()
    settings = get_settings()
    configure_logging(settings.log_level)

    try:
        client = GeminiClient(settings)
        run_excel(args.input_path, args.output_path, client, settings)
    except ExcelFormatError as exc:
        print(f"Invalid input Excel file: {exc}", file=sys.stderr)
        return 1
    except (ValueError, LLMConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

