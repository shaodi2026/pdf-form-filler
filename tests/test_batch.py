"""Batch runs: data loading, naming, conflicts and the report."""

import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pdf_form_filler.batch import (
    load_rows,
    render_name,
    run_batch,
    sanitize_filename,
)
from pdf_form_filler.fields import Field

FIELDS = [
    Field(name="name", required=True, max_length=30),
    Field(name="amount", type="number", required=True, min_value=0),
    Field(name="date", type="date", required=True),
]


class TestNaming(unittest.TestCase):
    def test_template_variables_from_row(self):
        name = render_name("{name}_{date}.pdf", {"name": "Alice", "date": "2026-01-15"}, 1)
        self.assertEqual(name, "Alice_2026-01-15.pdf")

    def test_index_and_today_fallback(self):
        name = render_name("{index}-{date}.pdf", {}, 7, today=date(2026, 3, 2))
        self.assertEqual(name, "7-2026-03-02.pdf")

    def test_unknown_variable_becomes_unnamed(self):
        name = render_name("{missing}.pdf", {}, 1)
        self.assertEqual(name, "unnamed.pdf")

    def test_pdf_suffix_appended_when_missing(self):
        self.assertEqual(render_name("{name}", {"name": "Bob"}, 1), "Bob.pdf")

    def test_sanitize_replaces_hostile_characters(self):
        self.assertEqual(sanitize_filename('a/b\\c:d*e?f"g<h>i|j'), "a_b_c_d_e_f_g_h_i_j")
        self.assertEqual(sanitize_filename("two words"), "two_words")
        self.assertEqual(sanitize_filename("...hidden"), "hidden")
        self.assertEqual(sanitize_filename(""), "unnamed")


class TestLoadRows(unittest.TestCase):
    def test_csv_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["name", "amount", "date"])
                writer.writerow(["Alice", "10", "2026-01-15"])
            rows = load_rows(path)
            self.assertEqual(rows, [{"name": "Alice", "amount": "10", "date": "2026-01-15"}])

    def test_json_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            path.write_text(json.dumps([{"name": "Bob", "amount": 5}]), encoding="utf-8")
            self.assertEqual(load_rows(path), [{"name": "Bob", "amount": 5}])

    def test_json_must_be_list_of_objects(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            path.write_text(json.dumps({"name": "Bob"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_rows(path)

    def test_unsupported_suffix_rejected(self):
        with self.assertRaises(ValueError):
            load_rows("data.xlsx")


class TestRunBatch(unittest.TestCase):
    def test_mixed_batch_report_and_files(self):
        rows = [
            {"name": "Alice", "amount": "10", "date": "2026-01-15"},
            {"name": "Bob", "amount": "abc", "date": "2026-01-16"},
            {"name": "Carol", "amount": "7", "date": "2026-02-30"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            report = run_batch(FIELDS, rows, tmp, name_template="{name}_{date}.pdf")
            self.assertEqual(report.total, 3)
            self.assertEqual(report.succeeded, 1)
            self.assertEqual(report.failed, 2)
            self.assertEqual(len(report.outputs), 1)
            out = Path(report.outputs[0])
            self.assertEqual(out.name, "Alice_2026-01-15.pdf")
            self.assertTrue(out.exists())
            self.assertIn(b"(Alice)", out.read_bytes())
            failed_rows = {f.row for f in report.failures}
            self.assertEqual(failed_rows, {2, 3})
            bob_errors = [f for f in report.failures if f.row == 2][0].errors
            self.assertTrue(any("not a valid number" in e for e in bob_errors))

    def test_name_conflicts_get_numeric_suffixes(self):
        rows = [
            {"name": "Alice", "amount": "1", "date": "2026-01-15"},
            {"name": "Alice", "amount": "2", "date": "2026-01-15"},
            {"name": "Alice", "amount": "3", "date": "2026-01-15"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            report = run_batch(FIELDS, rows, tmp, name_template="{name}.pdf")
            names = [Path(p).name for p in report.outputs]
            self.assertEqual(names, ["Alice.pdf", "Alice-2.pdf", "Alice-3.pdf"])
            for path in report.outputs:
                self.assertTrue(Path(path).exists())

    def test_conflict_with_preexisting_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Alice.pdf").write_bytes(b"old")
            rows = [{"name": "Alice", "amount": "1", "date": "2026-01-15"}]
            report = run_batch(FIELDS, rows, tmp, name_template="{name}.pdf")
            self.assertEqual(Path(report.outputs[0]).name, "Alice-2.pdf")
            self.assertEqual((Path(tmp) / "Alice.pdf").read_bytes(), b"old")

    def test_empty_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_batch(FIELDS, [], tmp)
            self.assertEqual((report.total, report.succeeded, report.failed), (0, 0, 0))
            self.assertIn("(none)", report.format_text())

    def test_report_dict_and_text(self):
        rows = [{"name": "Alice", "amount": "1", "date": "2026-01-15"}]
        with tempfile.TemporaryDirectory() as tmp:
            report = run_batch(FIELDS, rows, tmp, name_template="{name}.pdf")
            data = report.to_dict()
            self.assertEqual(data["succeeded"], 1)
            self.assertEqual(data["failures"], [])
            text = report.format_text()
            self.assertIn("Total rows: 1", text)
            self.assertIn("Succeeded: 1", text)
            self.assertIn("Alice.pdf", text)

    def test_replacement_warning_is_reported(self):
        rows = [{"name": "Alice 中文", "amount": "1", "date": "2026-01-15"}]
        with tempfile.TemporaryDirectory() as tmp:
            report = run_batch(FIELDS, rows, tmp)
            self.assertEqual(report.succeeded, 1)
            self.assertEqual(len(report.warnings), 1)
            self.assertIn("WinAnsi", report.warnings[0])


if __name__ == "__main__":
    unittest.main()
