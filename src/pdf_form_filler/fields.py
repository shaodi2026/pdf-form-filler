"""Form field definitions and a lightweight AcroForm field-name scanner.

A *field* describes one fillable slot on a form: its name, expected type,
validation rules and (optionally) where it is printed on the page.

The scanner in this module only *discovers* field names from PDFs whose
objects are stored uncompressed.  It does not modify the source PDF; see
``fill.py`` for how filled documents are produced.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

FIELD_TYPES = ("text", "number", "date")


@dataclass
class Field:
    """One form field definition.

    Attributes:
        name: Machine name used as the key in data rows (e.g. ``"amount"``).
        type: One of ``"text"``, ``"number"`` or ``"date"``.
        required: When true, an empty value fails validation.
        max_length: Maximum length of the (stripped) value, or ``None``.
        min_length: Minimum length of the (stripped) value, or ``None``.
        pattern: Regular expression the whole value must match
            (``re.fullmatch`` semantics), or ``None``.
        min_value: Inclusive lower bound for ``number`` fields, or ``None``.
        max_value: Inclusive upper bound for ``number`` fields, or ``None``.
        label: Human-readable label printed on the form.  Defaults to
            ``name``.
        x: Horizontal print position in PDF points from the left edge.
            Together with ``y`` this pins the field to a fixed spot on
            page 1; when either is ``None`` the field joins the automatic
            top-to-bottom flow layout.
        y: Vertical print position in PDF points from the top edge.
        font_size: Print size in points.
    """

    name: str
    type: str = "text"
    required: bool = False
    max_length: int | None = None
    min_length: int | None = None
    pattern: str | None = None
    min_value: float | None = None
    max_value: float | None = None
    label: str | None = None
    x: float | None = None
    y: float | None = None
    font_size: float = 11.0

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("field name must be a non-empty string")
        self.name = self.name.strip()
        if self.type not in FIELD_TYPES:
            raise ValueError(
                f"field {self.name!r}: type must be one of {FIELD_TYPES}, "
                f"got {self.type!r}"
            )
        if self.pattern is not None:
            re.compile(self.pattern)  # raise early on a broken pattern
        if self.max_length is not None and self.max_length < 0:
            raise ValueError(f"field {self.name!r}: max_length must be >= 0")
        if self.min_length is not None and self.min_length < 0:
            raise ValueError(f"field {self.name!r}: min_length must be >= 0")
        if (
            self.min_value is not None
            and self.max_value is not None
            and self.min_value > self.max_value
        ):
            raise ValueError(f"field {self.name!r}: min_value exceeds max_value")
        if self.label is None:
            self.label = self.name

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Field":
        """Build a field from a plain dict (e.g. parsed JSON)."""
        allowed = {
            "name", "type", "required", "max_length", "min_length",
            "pattern", "min_value", "max_value", "label", "x", "y",
            "font_size",
        }
        unknown = set(data) - allowed
        if unknown:
            raise ValueError(f"unknown field keys: {sorted(unknown)}")
        if "name" not in data:
            raise ValueError("field definition is missing 'name'")
        return cls(**data)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict of this definition."""
        return {
            "name": self.name,
            "type": self.type,
            "required": self.required,
            "max_length": self.max_length,
            "min_length": self.min_length,
            "pattern": self.pattern,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "label": self.label,
            "x": self.x,
            "y": self.y,
            "font_size": self.font_size,
        }


def load_fields(data: Any) -> list[Field]:
    """Load field definitions from parsed JSON data.

    Accepts either a list of field dicts or a dict with a ``"fields"``
    key holding that list.  Duplicate names are rejected.
    """
    if isinstance(data, dict):
        if "fields" not in data:
            raise ValueError("field spec dict must contain a 'fields' list")
        data = data["fields"]
    if not isinstance(data, list):
        raise ValueError("field spec must be a list of field dicts")
    fields = [Field.from_dict(item) for item in data]
    seen: set[str] = set()
    for f in fields:
        if f.name in seen:
            raise ValueError(f"duplicate field name: {f.name!r}")
        seen.add(f.name)
    return fields


# ---------------------------------------------------------------------------
# AcroForm field-name discovery (uncompressed objects only)
# ---------------------------------------------------------------------------

_LITERAL_RE = re.compile(rb"/T\s*\((?:\\.|[^\\()])*\)")
_HEX_RE = re.compile(rb"/T\s*<([0-9A-Fa-f\s]+)>")


def _unescape_literal(raw: bytes) -> str:
    """Decode the inside of a PDF literal string ``(...)``."""
    body = raw[raw.index(b"(") + 1 : -1]
    out = bytearray()
    i = 0
    while i < len(body):
        byte = body[i]
        if byte == 0x5C and i + 1 < len(body):  # backslash escape
            nxt = body[i + 1]
            mapping = {ord("n"): 10, ord("r"): 13, ord("t"): 9,
                       ord("("): 40, ord(")"): 41, ord("\\"): 92}
            if nxt in mapping:
                out.append(mapping[nxt])
                i += 2
            elif 48 <= nxt <= 55:  # up to 3 octal digits
                j = i + 1
                digits = b""
                while j < len(body) and len(digits) < 3 and 48 <= body[j] <= 55:
                    digits += bytes([body[j]])
                    j += 1
                out.append(int(digits, 8) & 0xFF)
                i = j
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(byte)
            i += 1
    if out[:2] == b"\xfe\xff":  # UTF-16BE with BOM
        return bytes(out[2:]).decode("utf-16-be", errors="replace")
    return bytes(out).decode("cp1252", errors="replace")


def extract_field_names(pdf_bytes: bytes) -> list[str]:
    """Scan raw PDF bytes for AcroForm field names (``/T`` entries).

    This is a discovery aid for building a field spec from an existing
    form template.  It only sees objects stored uncompressed in the
    file; fields hidden inside compressed object streams or encrypted
    files will not be found.  Names are returned de-duplicated, in
    first-seen order.
    """
    found: list[tuple[int, str]] = []
    for match in _LITERAL_RE.finditer(pdf_bytes):
        found.append((match.start(), _unescape_literal(match.group())))
    for match in _HEX_RE.finditer(pdf_bytes):
        hex_digits = re.sub(rb"\s+", b"", match.group(1))
        if len(hex_digits) % 2:
            hex_digits += b"0"
        raw = bytes.fromhex(hex_digits.decode("ascii"))
        if raw[:2] == b"\xfe\xff":
            name = raw[2:].decode("utf-16-be", errors="replace")
        else:
            name = raw.decode("cp1252", errors="replace")
        found.append((match.start(), name))
    names: list[str] = []
    seen: set[str] = set()
    for _, name in sorted(found):
        if name and name not in seen:
            seen.add(name)
            names.append(name)
    return names


def fields_from_names(names: Iterable[str]) -> list[Field]:
    """Turn discovered field names into plain text field definitions."""
    return [Field(name=n) for n in names]
