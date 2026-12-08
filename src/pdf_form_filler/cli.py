"""Command line entry point: ``python -m pdf_form_filler``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .batch import load_rows, run_batch
from .fields import extract_field_names, load_fields


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pdf-form-filler",
        description=(
            "Batch-fill PDF forms: validate CSV/JSON rows against a field "
            "spec and write one print-ready filled PDF per valid row."
        ),
    )
    parser.add_argument(
        "--fields",
        help="JSON field spec: a list of field dicts, or {\"fields\": [...]}",
    )
    parser.add_argument("--data", help="CSV or JSON data table")
    parser.add_argument("--out", default="output", help="output directory")
    parser.add_argument(
        "--template",
        default="{index}.pdf",
        help="output name template, e.g. '{name}_{date}.pdf'",
    )
    parser.add_argument("--title", help="title printed at the top of each form")
    parser.add_argument(
        "--scan",
        metavar="PDF",
        help="print AcroForm field names found in an uncompressed PDF and exit",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.scan:
        names = extract_field_names(Path(args.scan).read_bytes())
        for name in names:
            print(name)
        return 0

    if not args.fields or not args.data:
        parser.error("--fields and --data are required (or use --scan)")

    spec = json.loads(Path(args.fields).read_text(encoding="utf-8"))
    fields = load_fields(spec)
    title = args.title
    if title is None and isinstance(spec, dict):
        title = spec.get("title")
    rows = load_rows(args.data)
    report = run_batch(
        fields, rows, args.out, name_template=args.template, title=title
    )
    print(report.format_text())
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
