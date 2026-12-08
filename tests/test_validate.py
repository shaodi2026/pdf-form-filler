"""Field validation rules: required, type, length, pattern, range."""

import unittest

from pdf_form_filler.fields import Field
from pdf_form_filler.validate import validate_batch, validate_row, validate_value


def messages(errors):
    return [str(e) for e in errors]


class TestRequired(unittest.TestCase):
    def test_required_missing_fails(self):
        errors = validate_value(Field(name="n", required=True), None)
        self.assertEqual(messages(errors), ["n: is required but empty"])

    def test_required_blank_string_fails(self):
        errors = validate_value(Field(name="n", required=True), "   ")
        self.assertEqual(len(errors), 1)

    def test_optional_empty_passes_and_skips_other_checks(self):
        field = Field(name="n", type="number", pattern=r"\d+", min_length=3)
        self.assertEqual(validate_value(field, ""), [])


class TestNumber(unittest.TestCase):
    def setUp(self):
        self.field = Field(name="amount", type="number")

    def test_accepts_int_float_and_scientific(self):
        for value in ("42", "-3.5", "1e3", ".5", "7.", 12, 2.5):
            self.assertEqual(validate_value(self.field, value), [], value)

    def test_rejects_text_and_special_floats(self):
        for value in ("abc", "1,000", "nan", "inf", "-inf", "12a"):
            errors = validate_value(self.field, value)
            self.assertEqual(len(errors), 1, value)
            self.assertIn("not a valid number", errors[0].message)

    def test_range_bounds_are_inclusive(self):
        field = Field(name="amount", type="number", min_value=0, max_value=100)
        self.assertEqual(validate_value(field, "0"), [])
        self.assertEqual(validate_value(field, "100"), [])
        self.assertIn("below minimum", validate_value(field, "-1")[0].message)
        self.assertIn("above maximum", validate_value(field, "101")[0].message)


class TestDate(unittest.TestCase):
    def setUp(self):
        self.field = Field(name="d", type="date")

    def test_accepts_real_dates(self):
        self.assertEqual(validate_value(self.field, "2026-02-28"), [])
        self.assertEqual(validate_value(self.field, "2024-02-29"), [])  # leap

    def test_rejects_wrong_shape(self):
        for value in ("2026/01/15", "15-01-2026", "2026-1-5", "tomorrow"):
            errors = validate_value(self.field, value)
            self.assertIn("not a YYYY-MM-DD date", errors[0].message, value)

    def test_rejects_impossible_dates(self):
        for value in ("2026-02-30", "2025-02-29", "2026-13-01"):
            errors = validate_value(self.field, value)
            self.assertIn("not a real calendar date", errors[0].message, value)


class TestLengthAndPattern(unittest.TestCase):
    def test_max_length(self):
        field = Field(name="n", max_length=3)
        self.assertEqual(validate_value(field, "abc"), [])
        self.assertIn("longer than 3", validate_value(field, "abcd")[0].message)

    def test_min_length(self):
        field = Field(name="n", min_length=2)
        self.assertIn("shorter than 2", validate_value(field, "a")[0].message)

    def test_length_measured_after_stripping(self):
        field = Field(name="n", max_length=3)
        self.assertEqual(validate_value(field, "  abc  "), [])

    def test_pattern_must_match_whole_value(self):
        field = Field(name="code", pattern=r"[A-Z]{2}-\d{4}")
        self.assertEqual(validate_value(field, "AB-1234"), [])
        self.assertEqual(len(validate_value(field, "xAB-1234")), 1)
        self.assertEqual(len(validate_value(field, "AB-12345")), 1)

    def test_multiple_problems_are_all_reported(self):
        field = Field(name="code", pattern=r"\d+", max_length=2)
        errors = validate_value(field, "abcd")
        self.assertEqual(len(errors), 2)


class TestRows(unittest.TestCase):
    def setUp(self):
        self.fields = [
            Field(name="name", required=True),
            Field(name="amount", type="number", required=True),
        ]

    def test_valid_row(self):
        self.assertEqual(
            validate_row({"name": "Alice", "amount": "10"}, self.fields), []
        )

    def test_row_collects_errors_across_fields(self):
        errors = validate_row({"amount": "x"}, self.fields)
        self.assertEqual({e.field for e in errors}, {"name", "amount"})

    def test_extra_row_keys_are_ignored(self):
        row = {"name": "A", "amount": "1", "unrelated": "zzz"}
        self.assertEqual(validate_row(row, self.fields), [])

    def test_validate_batch_shape(self):
        rows = [{"name": "A", "amount": "1"}, {"name": "", "amount": "1"}]
        result = validate_batch(rows, self.fields)
        self.assertEqual([len(r) for r in result], [0, 1])


if __name__ == "__main__":
    unittest.main()
