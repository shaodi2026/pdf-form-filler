"""Zero-dependency PDF generation for filled, print-ready form pages.

This module writes real PDF 1.4 files from scratch (catalog, page tree,
uncompressed content streams and a correct cross-reference table) using
only the standard library.  Each filled form is a *new* document whose
pages carry the field labels and values laid out as text; the original
template PDF is never modified.  See the README "capability boundary"
section for what this does and does not cover.

Text is rendered with the built-in Helvetica / Helvetica-Bold Type 1
fonts in WinAnsiEncoding.  Characters outside WinAnsi (for example CJK
ideographs) cannot be drawn with a built-in font, so they are replaced
with ``?`` and counted in :class:`FillResult` so callers can warn.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from .fields import Field
from .validate import normalize_value

A4 = (595.28, 841.89)  # points
MARGIN = 56.0

# One drawable line: (x, y_from_top, font_size, bold, text)
Line = tuple[float, float, float, bool, str]


@dataclass(frozen=True)
class FillResult:
    """Outcome of writing one filled PDF."""

    path: Path
    pages: int
    replaced_chars: int  # characters not representable in WinAnsi


def _encode_pdf_text(text: str) -> tuple[bytes, int]:
    """Encode text for a PDF literal string; returns (bytes, replaced)."""
    cleaned = text.replace("\r", " ").replace("\n", " ")
    replaced = 0
    for ch in cleaned:
        try:
            ch.encode("cp1252")
        except UnicodeEncodeError:
            replaced += 1
    encoded = cleaned.encode("cp1252", errors="replace")
    encoded = (
        encoded.replace(b"\\", b"\\\\")
        .replace(b"(", b"\\(")
        .replace(b")", b"\\)")
    )
    return encoded, replaced


def _content_stream(lines: Sequence[Line], page_size: tuple[float, float]) -> bytes:
    _, height = page_size
    chunks: list[bytes] = []
    for x, y_top, size, bold, text in lines:
        encoded, _ = _encode_pdf_text(text)
        font = b"F2" if bold else b"F1"
        y = height - y_top
        chunks.append(
            b"BT /" + font + b" " + f"{size:.1f}".encode()
            + b" Tf " + f"{x:.2f} {y:.2f}".encode()
            + b" Td (" + encoded + b") Tj ET\n"
        )
    return b"".join(chunks)


def build_pdf(
    pages: Sequence[Sequence[Line]],
    page_size: tuple[float, float] = A4,
    title: str = "Filled Form",
) -> bytes:
    """Assemble a complete PDF document from laid-out text lines."""
    if not pages:
        pages = [[]]
    width, height = page_size
    page_ids = [5 + 2 * i for i in range(len(pages))]
    content_ids = [6 + 2 * i for i in range(len(pages))]
    info_id = 5 + 2 * len(pages)

    objects: dict[int, bytes] = {}
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[2] = f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode()
    objects[3] = (
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
        b"/Encoding /WinAnsiEncoding >>"
    )
    objects[4] = (
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
        b"/Encoding /WinAnsiEncoding >>"
    )
    for i, lines in enumerate(pages):
        objects[page_ids[i]] = (
            f"<< /Type /Page /Parent 2 0 R "
            f"/MediaBox [0 0 {width:.2f} {height:.2f}] "
            f"/Contents {content_ids[i]} 0 R "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>"
        ).encode()
        stream = _content_stream(lines, page_size)
        objects[content_ids[i]] = (
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n"
            + stream + b"endstream"
        )
    title_bytes, _ = _encode_pdf_text(title)
    objects[info_id] = (
        b"<< /Title (" + title_bytes + b") /Producer (pdf-form-filler) >>"
    )

    out = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    for oid in sorted(objects):
        offsets[oid] = len(out)
        out += f"{oid} 0 obj\n".encode() + objects[oid] + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {info_id + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for oid in range(1, info_id + 1):
        out += f"{offsets[oid]:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {info_id + 1} /Root 1 0 R "
        f"/Info {info_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    ).encode()
    return bytes(out)


def layout_pages(
    fields: Sequence[Field],
    row: Mapping[str, Any],
    title: str | None = None,
    page_size: tuple[float, float] = A4,
) -> list[list[Line]]:
    """Lay out labels and values for one row across one or more pages.

    Fields with both ``x`` and ``y`` set are pinned to that position on
    page 1 (points from the top-left corner).  All other fields flow
    top-to-bottom in definition order, spilling onto new pages when the
    current page fills up.  Long values wrap onto extra lines.
    """
    width, height = page_size
    pages: list[list[Line]] = []
    lines: list[Line] = []
    y = MARGIN
    if title:
        lines.append((MARGIN, y, 16.0, True, title))
        y += 30.0

    for field in fields:
        value = normalize_value(row.get(field.name))
        size = float(field.font_size)
        if field.x is not None and field.y is not None:
            lines.append(
                (float(field.x), float(field.y), size, False,
                 f"{field.label}: {value}")
            )
            continue
        wrap_width = max(10, int((width - 2 * MARGIN - 16) / (size * 0.52)))
        wrapped = textwrap.wrap(value, width=wrap_width) or [""]
        needed = (size + 4) + len(wrapped) * (size + 3) + 8
        if y + needed > height - MARGIN and lines:
            pages.append(lines)
            lines = []
            y = MARGIN
        lines.append((MARGIN, y, size, True, f"{field.label}:"))
        y += size + 4
        for chunk in wrapped:
            lines.append((MARGIN + 16, y, size, False, chunk))
            y += size + 3
        y += 8
    pages.append(lines)
    return pages


def fill_form(
    fields: Sequence[Field],
    row: Mapping[str, Any],
    out_path: str | Path,
    title: str | None = None,
    page_size: tuple[float, float] = A4,
) -> FillResult:
    """Write one filled PDF for ``row`` and return a :class:`FillResult`."""
    pages = layout_pages(fields, row, title=title, page_size=page_size)
    replaced = 0
    for lines in pages:
        for _, _, _, _, text in lines:
            _, count = _encode_pdf_text(text)
            replaced += count
    data = build_pdf(pages, page_size=page_size, title=title or "Filled Form")
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return FillResult(path=path, pages=len(pages), replaced_chars=replaced)
