"""Batch outcome reporting: counts, failures and the output manifest."""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from typing import Any


@dataclass
class RowFailure:
    """Why one data row produced no output file."""

    row: int  # 1-based row number in the input data
    errors: list[str]


@dataclass
class BatchReport:
    """Summary of a batch run.

    ``outputs`` holds the paths of the PDFs that were written, in row
    order.  ``failures`` holds one entry per rejected row with every
    validation message for that row.  ``warnings`` holds non-fatal
    notes (for example characters replaced during PDF rendering).
    """

    total: int = 0
    succeeded: int = 0
    failed: int = 0
    outputs: list[str] = dc_field(default_factory=list)
    failures: list[RowFailure] = dc_field(default_factory=list)
    warnings: list[str] = dc_field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable summary."""
        return {
            "total": self.total,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "outputs": list(self.outputs),
            "failures": [
                {"row": f.row, "errors": list(f.errors)} for f in self.failures
            ],
            "warnings": list(self.warnings),
        }

    def format_text(self) -> str:
        """Render a deterministic plain-text report."""
        lines = [
            "Batch report",
            f"Total rows: {self.total}",
            f"Succeeded: {self.succeeded}",
            f"Failed: {self.failed}",
            "Outputs:",
        ]
        if self.outputs:
            lines.extend(f"  - {path}" for path in self.outputs)
        else:
            lines.append("  (none)")
        lines.append("Failures:")
        if self.failures:
            for failure in self.failures:
                for message in failure.errors:
                    lines.append(f"  - row {failure.row}: {message}")
        else:
            lines.append("  (none)")
        if self.warnings:
            lines.append("Warnings:")
            lines.extend(f"  - {note}" for note in self.warnings)
        return "\n".join(lines)
