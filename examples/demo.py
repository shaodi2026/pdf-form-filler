"""End-to-end demo: validate three rows and batch-generate filled PDFs.

Run from the repository root:

    PYTHONPATH=src python3 examples/demo.py

Outputs land in ``examples/output/``.  One row is deliberately invalid
so the report shows how failures are itemised.
"""

import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pdf_form_filler import Field, run_batch  # noqa: E402


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    out_dir = Path("examples/output")
    if out_dir.exists():
        shutil.rmtree(out_dir)

    fields = [
        Field(name="name", label="Name", required=True, max_length=30),
        Field(name="amount", label="Amount", type="number",
              required=True, min_value=0),
        Field(name="date", label="Date", type="date", required=True),
        Field(name="code", label="Code", pattern=r"[A-Z]{2}-\d{4}"),
    ]
    rows = [
        {"name": "Alice", "amount": "120.50", "date": "2026-01-15", "code": "AB-1234"},
        {"name": "Bob", "amount": "abc", "date": "2026-01-16", "code": "CD-5678"},
        {"name": "Alice", "amount": "80", "date": "2026-01-15", "code": "EF-9012"},
    ]

    report = run_batch(
        fields,
        rows,
        out_dir,
        name_template="{name}_{date}.pdf",
        title="Payment Notice",
    )
    print(report.format_text())

    first = Path(report.outputs[0])
    data = first.read_bytes()
    print(f"PDF check: {first.name} starts with %PDF: {data.startswith(b'%PDF')}")
    print(f"PDF check: {first.name} contains (Alice): {b'(Alice)' in data}")
    print(f"PDF check: {first.name} contains (120.50): {b'(120.50)' in data}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
