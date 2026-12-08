"""Batch driving: load a data table, validate rows, write filled PDFs.

One input row produces at most one output PDF.  Rows that fail
validation produce no file and are itemised in the returned
:class:`~pdf_form_filler.report.BatchReport`; valid rows are never
blocked by invalid neighbours.

Output naming uses a template such as ``"{name}_{date}.pdf"``.
Variables come from the row itself, plus ``{index}`` (1-based row
number) and ``{date}`` (the row's own ``date`` value when present,
otherwise today's ISO date).  Unknown variables render as
``"unnamed"``.  Rendered names are sanitised for the filesystem and
collisions are avoided by appending ``-2``, ``-3``, ... before the
``.pdf`` suffix.
"""

from __future__ import annotations

import csv
import json
import re
import string
from datetime import date
from pathlib import Path
from typing import Any, Mapping, Sequence

from .fields import Field
from .fill import A4, fill_form
from .report import BatchReport, RowFailure
from .validate import normalize_value, validate_row

_INVALID_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_WHITESPACE = re.compile(r"\s+")


def load_rows(path: str | Path) -> list[dict[str, Any]]:
    """Load data rows from a ``.csv`` or ``.json`` file.

    CSV files need a header row whose column names match field names.
    JSON files must contain a list of objects.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                return []
            return [dict(row) for row in reader]
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list) or not all(
            isinstance(item, dict) for item in data
        ):
            raise ValueError("JSON data must be a list of objects")
        return data
    raise ValueError(f"unsupported data file type: {path.suffix!r} (use .csv or .json)")


def sanitize_filename(name: str) -> str:
    """Make a rendered template safe to use as a file name.

    Path separators and other filesystem-hostile characters become
    ``_``, whitespace runs collapse to ``_`` and leading dots are
    stripped.  An empty result becomes ``"unnamed"``.
    """
    cleaned = _INVALID_CHARS.sub("_", name)
    cleaned = _WHITESPACE.sub("_", cleaned)
    cleaned = cleaned.lstrip(".")
    return cleaned or "unnamed"


def render_name(
    template: str,
    row: Mapping[str, Any],
    index: int,
    today: date | None = None,
) -> str:
    """Render an output file name for one row from a template."""
    values: dict[str, str] = {
        key: normalize_value(value) for key, value in row.items()
    }
    values["index"] = str(index)
    if not values.get("date"):
        values["date"] = (today or date.today()).isoformat()
    parts: list[str] = []
    for literal, var, spec, _conversion in string.Formatter().parse(template):
        parts.append(literal)
        if var is None:
            continue
        value = values.get(var, "unnamed") or "unnamed"
        if spec:
            try:
                value = format(value, spec)
            except (ValueError, TypeError):
                pass
        parts.append(value)
    name = sanitize_filename("".join(parts))
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    return name


def unique_path(directory: Path, filename: str, taken: set[str]) -> Path:
    """Return a collision-free path, suffixing ``-2``, ``-3`` as needed."""
    candidate = filename
    stem = filename[:-4] if filename.lower().endswith(".pdf") else filename
    counter = 2
    while candidate in taken or (directory / candidate).exists():
        candidate = f"{stem}-{counter}.pdf"
        counter += 1
    taken.add(candidate)
    return directory / candidate


def run_batch(
    fields: Sequence[Field],
    rows: Sequence[Mapping[str, Any]],
    out_dir: str | Path,
    name_template: str = "{index}.pdf",
    title: str | None = None,
    page_size: tuple[float, float] = A4,
) -> BatchReport:
    """Validate every row and write a filled PDF for each valid one."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    report = BatchReport(total=len(rows))
    taken: set[str] = set()
    for index, row in enumerate(rows, start=1):
        errors = validate_row(row, fields)
        if errors:
            report.failed += 1
            report.failures.append(
                RowFailure(row=index, errors=[str(e) for e in errors])
            )
            continue
        filename = render_name(name_template, row, index)
        path = unique_path(directory, filename, taken)
        result = fill_form(fields, row, path, title=title, page_size=page_size)
        report.succeeded += 1
        report.outputs.append(str(result.path))
        if result.replaced_chars:
            report.warnings.append(
                f"row {index}: {result.replaced_chars} character(s) outside "
                f"WinAnsi were replaced with '?' in {path.name}"
            )
    return report
