"""Randomised cross-checks against an independent brute-force reference.

The reference implementations below are written directly from the
documented validation and naming contracts, in a deliberately naive
style, without calling the library.  Random field specs and data rows
are generated with fixed seeds; for every scenario the library must
agree with the reference on:

* which fields are flagged per row,
* how many rows succeed / fail in a batch,
* the exact output file names (including conflict suffixes),
* and every produced file must exist on disk, start with ``%PDF`` and
  contain the row's name value as a text marker.
"""

import random
import re
import string
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from pdf_form_filler.batch import run_batch
from pdf_form_filler.fields import load_fields
from pdf_form_filler.validate import validate_row

# ---------------------------------------------------------------------------
# Independent brute-force reference (from the documented contracts)
# ---------------------------------------------------------------------------

NUMBER_PATTERN = r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?"


def brute_flagged_fields(spec, row):
    """Return the set of field names that violate any rule."""
    flagged = set()
    for field in spec:
        name = field["name"]
        raw = row.get(name)
        text = "" if raw is None else str(raw).strip()
        if text == "":
            if field.get("required"):
                flagged.add(name)
            continue
        kind = field.get("type", "text")
        if kind == "number":
            if re.fullmatch(NUMBER_PATTERN, text) is None:
                flagged.add(name)
            else:
                value = float(text)
                if field.get("min_value") is not None and value < field["min_value"]:
                    flagged.add(name)
                if field.get("max_value") is not None and value > field["max_value"]:
                    flagged.add(name)
        elif kind == "date":
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) is None:
                flagged.add(name)
            else:
                try:
                    datetime.strptime(text, "%Y-%m-%d")
                except ValueError:
                    flagged.add(name)
        if field.get("min_length") is not None and len(text) < field["min_length"]:
            flagged.add(name)
        if field.get("max_length") is not None and len(text) > field["max_length"]:
            flagged.add(name)
        if field.get("pattern") and re.fullmatch(field["pattern"], text) is None:
            flagged.add(name)
    return flagged


def brute_sanitize(name):
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name)
    cleaned = re.sub(r"\s+", "_", cleaned).lstrip(".")
    return cleaned or "unnamed"


def brute_render(template, row, index):
    values = {k: ("" if v is None else str(v).strip()) for k, v in row.items()}
    values["index"] = str(index)
    if not values.get("date"):
        values["date"] = datetime.now().strftime("%Y-%m-%d")
    parts = []
    for literal, var, _spec, _conv in string.Formatter().parse(template):
        parts.append(literal)
        if var is not None:
            parts.append(values.get(var) or "unnamed")
    name = brute_sanitize("".join(parts))
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    return name


def brute_batch_names(spec, rows, template):
    """Expected output file names for the valid rows, in order."""
    taken = set()
    names = []
    for index, row in enumerate(rows, start=1):
        if brute_flagged_fields(spec, row):
            continue
        candidate = brute_render(template, row, index)
        stem = candidate[:-4]
        counter = 2
        while candidate in taken:
            candidate = f"{stem}-{counter}.pdf"
            counter += 1
        taken.add(candidate)
        names.append(candidate)
    return names


# ---------------------------------------------------------------------------
# Random scenario generation
# ---------------------------------------------------------------------------

TEXT_POOL = ["Alice", "Bob", "Carol Smith", "x", "a longer value here", "", "  ", None]
NUMBER_POOL = ["0", "42", "-3.5", "1e2", "abc", "12a", "999", "-1", "", None, 7, 2.5]
DATE_POOL = ["2026-01-15", "2024-02-29", "2026-02-30", "15/01/2026", "2026-1-5", "", None]
CODE_POOL = ["AB-1234", "ZZ-0000", "ab-1234", "AB-123", "AB-12345", "", None]


def random_spec(rng):
    spec = [
        {"name": "name", "type": "text", "required": rng.random() < 0.7,
         "max_length": rng.choice([None, 5, 12, 30])},
        {"name": "amount", "type": "number", "required": rng.random() < 0.7,
         "min_value": rng.choice([None, 0, -10]),
         "max_value": rng.choice([None, 100, 1000])},
        {"name": "date", "type": "date", "required": rng.random() < 0.5},
        {"name": "code", "type": "text", "required": False,
         "pattern": r"[A-Z]{2}-\d{4}", "min_length": rng.choice([None, 7])},
    ]
    # keep ranges consistent
    amount = spec[1]
    if amount["min_value"] is not None and amount["max_value"] is not None \
            and amount["min_value"] > amount["max_value"]:
        amount["min_value"], amount["max_value"] = amount["max_value"], amount["min_value"]
    return spec


def random_row(rng):
    row = {
        "name": rng.choice(TEXT_POOL),
        "amount": rng.choice(NUMBER_POOL),
        "date": rng.choice(DATE_POOL),
        "code": rng.choice(CODE_POOL),
    }
    if rng.random() < 0.15:
        row.pop(rng.choice(list(row)))
    return row


class TestRandomCrossCheck(unittest.TestCase):
    def test_validation_agrees_with_reference(self):
        for seed in range(40):
            rng = random.Random(20261209 + seed)
            spec = random_spec(rng)
            fields = load_fields(spec)
            for _ in range(12):
                row = random_row(rng)
                expected = brute_flagged_fields(spec, row)
                actual = {e.field for e in validate_row(row, fields)}
                self.assertEqual(
                    actual, expected,
                    f"seed={seed} spec={spec} row={row}",
                )

    def test_batch_agrees_with_reference(self):
        templates = ["{name}_{date}.pdf", "{index}.pdf", "{name}.pdf", "form-{code}"]
        for seed in range(25):
            rng = random.Random(777000 + seed)
            spec = random_spec(rng)
            fields = load_fields(spec)
            rows = [random_row(rng) for _ in range(rng.randint(1, 10))]
            template = rng.choice(templates)
            expected_names = brute_batch_names(spec, rows, template)
            expected_failed = len(rows) - len(expected_names)
            with tempfile.TemporaryDirectory() as tmp:
                report = run_batch(fields, rows, tmp, name_template=template)
                self.assertEqual(report.total, len(rows), f"seed={seed}")
                self.assertEqual(report.succeeded, len(expected_names), f"seed={seed}")
                self.assertEqual(report.failed, expected_failed, f"seed={seed}")
                actual_names = [Path(p).name for p in report.outputs]
                self.assertEqual(actual_names, expected_names, f"seed={seed}")
                # every file is real and carries its row's name marker
                valid_rows = [
                    r for r in rows if not brute_flagged_fields(spec, r)
                ]
                for path_str, row in zip(report.outputs, valid_rows):
                    path = Path(path_str)
                    self.assertTrue(path.exists(), path_str)
                    data = path.read_bytes()
                    self.assertTrue(data.startswith(b"%PDF"))
                    name_value = str(row.get("name") or "").strip()
                    if name_value and all(ord(c) < 128 for c in name_value) \
                            and "(" not in name_value and "\\" not in name_value:
                        self.assertIn(
                            f"({name_value})".encode(), data,
                            f"seed={seed} row={row}",
                        )
                # failure rows in the report match the reference exactly
                expected_failure_rows = {
                    i for i, r in enumerate(rows, start=1)
                    if brute_flagged_fields(spec, r)
                }
                self.assertEqual(
                    {f.row for f in report.failures}, expected_failure_rows,
                    f"seed={seed}",
                )


if __name__ == "__main__":
    unittest.main()
