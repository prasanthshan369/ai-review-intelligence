from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.agents.response_generator import ResponseDependencies
    from core.config import Settings
    from core.schemas import ResponseBatchResult


def _ensure_repo_on_path() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be >= 1")
    return parsed


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run Agent 3 analysis and Agent 4 (Review Response Intelligence) replies "
            "on an Excel input file."
        )
    )
    parser.add_argument("input_path", type=Path, help="Path to the input Excel workbook (.xlsx)")
    parser.add_argument("output_path", type=Path, help="Path for the Agent 4 output workbook")
    parser.add_argument(
        "--brand-config", type=Path, default=None, help="JSON file of brand voices"
    )
    parser.add_argument(
        "--agent3-output",
        type=Path,
        default=None,
        help="Also write the Agent 3 Excel report (no extra LLM calls)",
    )
    parser.add_argument(
        "--limit",
        type=_positive_int,
        default=None,
        help="Process only the first N valid reviews (quota-safe live runs)",
    )
    return parser.parse_args(argv)


async def _run_pipeline(
    input_path: Path,
    output_path: Path,
    *,
    settings: Settings,
    deps: ResponseDependencies,
    brand_config: Path | None,
    agent3_output: Path | None,
    limit: int | None,
) -> ResponseBatchResult:
    from core.agents.response_generator import load_brand_voices, run_review_response_pipeline
    from core.agents.review_intelligence import build_review_intelligence_graph
    from core.attributes import AttributeCatalog
    from core.excel import read_reviews_excel, write_agent3_excel, write_response_excel

    brand_voices = load_brand_voices(brand_config)
    read_result = read_reviews_excel(input_path)
    print(
        f"Loaded {len(read_result.reviews)} valid review(s), "
        f"{len(read_result.errors)} invalid row(s)."
    )
    for row_err in read_result.errors:
        print(
            f"  Invalid row {row_err.row_number} "
            f"(review_id={row_err.review_id or '-'}): {row_err.reason}"
        )
    if not read_result.reviews:
        raise ValueError("No valid reviews to process.")

    reviews = read_result.reviews[:limit] if limit is not None else read_result.reviews
    if len(reviews) < len(read_result.reviews):
        print(f"Processing only the first {len(reviews)} valid review(s) (--limit).")

    # One client serves both agents, so Agent 3 and Agent 4 share LLM_MODE and quota.
    graph = build_review_intelligence_graph(
        deps.llm,
        max_corrections=settings.evidence_correction_retries,
        supported_languages=settings.review_intelligence_supported_languages,
    )
    analysis, responses = await run_review_response_pipeline(
        reviews,
        brand_voices=brand_voices,
        review_intelligence_graph=graph,
        catalog=AttributeCatalog(),
        response_deps=deps,
        settings=settings,
    )
    write_response_excel(output_path, responses, reviews, invalid_rows=read_result.errors)
    if agent3_output is not None:
        write_agent3_excel(agent3_output, reviews, analysis)
        print(f"Wrote Agent 3 Excel report to {agent3_output}")
    return responses


def _print_summary(result: ResponseBatchResult, output_path: Path) -> None:
    from core.schemas import RowStatus

    print(
        f"Agent 4 completed: total={result.total}, succeeded={result.succeeded}, "
        f"failed={result.failed}, flagged={result.flagged}, "
        f"approval_required={result.approval_required}, "
        f"auto_approved={result.auto_approved}, low_uniqueness={result.low_uniqueness}"
    )
    for output in result.results:
        if output.status == RowStatus.Failed:
            print(f"  Failed review_id={output.review_id}: {output.error_details}")
    print(f"Wrote Agent 4 Excel report to {output_path}")


def run_excel(
    input_path: Path,
    output_path: Path,
    *,
    settings: Settings,
    deps: ResponseDependencies | None = None,
    brand_config: Path | None = None,
    agent3_output: Path | None = None,
    limit: int | None = None,
) -> ResponseBatchResult:
    """Read reviews, run Agent 3 then Agent 4, write the Agent 4 workbook and print counts.

    Review and reply text are never printed. Dependencies built here are closed here.
    """
    _ensure_repo_on_path()
    from core.agents.response_generator import build_response_dependencies

    async def _main() -> ResponseBatchResult:
        owned = deps is None
        active = deps or build_response_dependencies(settings)
        try:
            return await _run_pipeline(
                input_path,
                output_path,
                settings=settings,
                deps=active,
                brand_config=brand_config,
                agent3_output=agent3_output,
                limit=limit,
            )
        finally:
            if owned:
                await active.close()

    result = asyncio.run(_main())
    _print_summary(result, output_path)
    return result


def main(argv: list[str] | None = None) -> int:
    _ensure_repo_on_path()

    from core.agents.response_generator import BrandConfigError
    from core.config import get_settings
    from core.excel import ExcelFormatError
    from core.llm import LLMConfigError
    from core.logging_config import configure_logging

    args = _parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)

    try:
        run_excel(
            args.input_path,
            args.output_path,
            settings=settings,
            brand_config=args.brand_config,
            agent3_output=args.agent3_output,
            limit=args.limit,
        )
    except ExcelFormatError as exc:
        print(f"Invalid input Excel file: {exc}", file=sys.stderr)
        return 1
    except BrandConfigError as exc:
        print(f"Invalid brand config: {exc}", file=sys.stderr)
        return 1
    except (ValueError, LLMConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
