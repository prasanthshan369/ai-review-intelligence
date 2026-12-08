"""Sheet-writing helpers shared by the Agent 3 and Agent 4 Excel writers."""

from collections.abc import Sequence
from pathlib import Path
from typing import IO, Any

from openpyxl.styles import Font  # type: ignore[import-untyped]
from openpyxl.utils import get_column_letter  # type: ignore[import-untyped]

_MIN_COL_WIDTH = 12
_MAX_COL_WIDTH = 50


def resolve_output_target(path: str | Path | IO[bytes]) -> Path | IO[bytes]:
    """Return a path (parent folders created) or a writable binary stream."""
    if isinstance(path, (str, Path)):
        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        return output_path
    if not callable(getattr(path, "write", None)):
        raise TypeError("path must be a file path or writable binary stream")
    return path


def write_sheet(
    sheet: Any,
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
) -> None:
    """Bold frozen header, literal-text string cells and bounded column widths."""
    header_font = Font(bold=True)
    sheet.append(list(headers))
    for cell in sheet[1]:
        cell.font = header_font
    sheet.freeze_panes = "A2"

    widths = [len(header) for header in headers]
    for row_idx, row in enumerate(rows, start=2):
        for col_idx, value in enumerate(row, start=1):
            cell = sheet.cell(row=row_idx, column=col_idx, value=value)
            if isinstance(value, str):
                # Force literal text type after assignment to block formula injection
                # on strings starting with =, +, -, or @ without altering cell text.
                cell.data_type = "s"
                widths[col_idx - 1] = max(widths[col_idx - 1], len(value))
            elif value is not None:
                widths[col_idx - 1] = max(widths[col_idx - 1], len(str(value)))

    for idx, width in enumerate(widths, start=1):
        bounded = min(max(width + 2, _MIN_COL_WIDTH), _MAX_COL_WIDTH)
        sheet.column_dimensions[get_column_letter(idx)].width = bounded
