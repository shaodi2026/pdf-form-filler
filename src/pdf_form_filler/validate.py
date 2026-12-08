"""Row validation against field definitions.

Validation semantics (the contract the tests pin down):

* A row value is normalised with ``str(value).strip()``; ``None`` and
  missing keys become ``""``.
* An empty value fails only when the field is ``required``; optional
  empty fields skip every other check.
* ``number`` values must match a plain decimal/scientific pattern
  (``nan``/``inf`` spellings are rejected) and respect
  ``min_value``/``max_value`` when set.
* ``date`` values must be real calendar dates in ``YYYY-MM-DD`` form.
* ``min_length``/``max_length`` measure the stripped value.
* ``pattern`` must match the *whole* stripped value
  (``re.fullmatch``).

All applicable problems are collected, so one field can contribute
several errors (for example a length error plus a pattern error).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping, Sequence

from .fields import Field

_NUMBER_RE = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class FieldError:
    """A single validation problem on one field of one row."""

    field: str
    message: str
    value: str = ""

    def __str__(self) -> str:
        return f"{self.field}: {self.message}"


def normalize_value(value: Any) -> str:
    """Normalise a raw row value to the string validation works on."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip()


def validate_value(field: Field, value: Any) -> list[FieldError]:
    """Validate one value against one field definition."""
    text = normalize_value(value)
    errors: list[FieldError] = []

    if text == "":
        if field.required:
            errors.append(FieldError(field.name, "is required but empty", text))
        return errors

    if field.type == "number":
        if _NUMBER_RE.fullmatch(text) is None:
            errors.append(
                FieldError(field.name, f"not a valid number: {text!r}", text)
            )
        else:
            number = float(text)
            if field.min_value is not None and number < field.min_value:
                errors.append(
                    FieldError(
                        field.name,
                        f"below minimum {field.min_value:g}: {text!r}",
                        text,
                    )
                )
            if field.max_value is not None and number > field.max_value:
                errors.append(
                    FieldError(
                        field.name,
                        f"above maximum {field.max_value:g}: {text!r}",
                        text,
                    )
                )
    elif field.type == "date":
        if _DATE_RE.fullmatch(text) is None:
            errors.append(
                FieldError(
                    field.name,
                    f"not a YYYY-MM-DD date: {text!r}",
                    text,
                )
            )
        else:
            try:
                datetime.strptime(text, "%Y-%m-%d")
            except ValueError:
                errors.append(
                    FieldError(
                        field.name,
                        f"not a real calendar date: {text!r}",
                        text,
                    )
                )

    if field.min_length is not None and len(text) < field.min_length:
        errors.append(
            FieldError(
                field.name,
                f"shorter than {field.min_length} characters: {text!r}",
                text,
            )
        )
    if field.max_length is not None and len(text) > field.max_length:
        errors.append(
            FieldError(
                field.name,
                f"longer than {field.max_length} characters: {text!r}",
                text,
            )
        )
    if field.pattern is not None and re.fullmatch(field.pattern, text) is None:
        errors.append(
            FieldError(
                field.name,
                f"does not match pattern {field.pattern!r}: {text!r}",
                text,
            )
        )
    return errors


def validate_row(
    row: Mapping[str, Any], fields: Sequence[Field]
) -> list[FieldError]:
    """Validate one data row; returns every problem found (may be empty)."""
    errors: list[FieldError] = []
    for field in fields:
        errors.extend(validate_value(field, row.get(field.name)))
    return errors


def validate_batch(
    rows: Sequence[Mapping[str, Any]], fields: Sequence[Field]
) -> list[list[FieldError]]:
    """Validate every row, returning one error list per row."""
    return [validate_row(row, fields) for row in rows]
