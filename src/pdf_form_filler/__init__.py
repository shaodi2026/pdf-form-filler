"""pdf-form-filler: batch-fill PDF forms from CSV/JSON data, zero dependencies.

Define fields once, feed a data table, get one validated, print-ready
filled PDF per valid row plus a report of everything that failed and
why.  See the README for the capability boundary of the built-in PDF
writer.
"""

from .batch import load_rows, render_name, run_batch, sanitize_filename
from .fields import Field, extract_field_names, fields_from_names, load_fields
from .fill import FillResult, build_pdf, fill_form, layout_pages
from .report import BatchReport, RowFailure
from .validate import FieldError, validate_batch, validate_row, validate_value

__version__ = "0.1.0"

__all__ = [
    "BatchReport",
    "Field",
    "FieldError",
    "FillResult",
    "RowFailure",
    "build_pdf",
    "extract_field_names",
    "fields_from_names",
    "fill_form",
    "layout_pages",
    "load_fields",
    "load_rows",
    "render_name",
    "run_batch",
    "sanitize_filename",
    "validate_batch",
    "validate_row",
    "validate_value",
]
