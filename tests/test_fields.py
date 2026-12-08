"""Field definitions and AcroForm name discovery."""

import unittest

from pdf_form_filler.fields import (
    Field,
    extract_field_names,
    fields_from_names,
    load_fields,
)


class TestField(unittest.TestCase):
    def test_defaults_label_to_name(self):
        self.assertEqual(Field(name="amount").label, "amount")

    def test_name_is_stripped(self):
        self.assertEqual(Field(name="  amount ").name, "amount")

    def test_empty_name_rejected(self):
        with self.assertRaises(ValueError):
            Field(name="   ")

    def test_unknown_type_rejected(self):
        with self.assertRaises(ValueError):
            Field(name="x", type="checkbox")

    def test_broken_pattern_rejected_early(self):
        with self.assertRaises(Exception):
            Field(name="x", pattern="[unclosed")

    def test_inverted_value_range_rejected(self):
        with self.assertRaises(ValueError):
            Field(name="x", type="number", min_value=10, max_value=1)

    def test_from_dict_round_trip(self):
        original = Field(
            name="code", required=True, pattern=r"[A-Z]{2}-\d{4}",
            max_length=7, label="Code",
        )
        clone = Field.from_dict(original.to_dict())
        self.assertEqual(clone, original)

    def test_from_dict_rejects_unknown_keys(self):
        with self.assertRaises(ValueError):
            Field.from_dict({"name": "x", "colour": "red"})

    def test_from_dict_requires_name(self):
        with self.assertRaises(ValueError):
            Field.from_dict({"type": "text"})


class TestLoadFields(unittest.TestCase):
    def test_loads_list(self):
        fields = load_fields([{"name": "a"}, {"name": "b", "type": "date"}])
        self.assertEqual([f.name for f in fields], ["a", "b"])
        self.assertEqual(fields[1].type, "date")

    def test_loads_wrapped_dict(self):
        fields = load_fields({"title": "T", "fields": [{"name": "a"}]})
        self.assertEqual(len(fields), 1)

    def test_duplicate_names_rejected(self):
        with self.assertRaises(ValueError):
            load_fields([{"name": "a"}, {"name": "a"}])

    def test_bad_shape_rejected(self):
        with self.assertRaises(ValueError):
            load_fields({"nope": []})
        with self.assertRaises(ValueError):
            load_fields("a,b,c")


class TestExtractFieldNames(unittest.TestCase):
    def test_literal_and_hex_names_in_order(self):
        pdf = (
            b"%PDF-1.4\n"
            b"1 0 obj << /T (full_name) /FT /Tx >> endobj\n"
            b"2 0 obj << /T <616765> /FT /Tx >> endobj\n"  # "age"
            b"3 0 obj << /T (full_name) /FT /Tx >> endobj\n"
        )
        self.assertEqual(extract_field_names(pdf), ["full_name", "age"])

    def test_escaped_parentheses_in_name(self):
        pdf = b"<< /T (note \\(v2\\)) >>"
        self.assertEqual(extract_field_names(pdf), ["note (v2)"])

    def test_utf16_hex_name(self):
        raw = "姓名".encode("utf-16-be")
        pdf = b"<< /T <FEFF" + raw.hex().encode() + b"> >>"
        self.assertEqual(extract_field_names(pdf), ["姓名"])

    def test_no_fields_returns_empty(self):
        self.assertEqual(extract_field_names(b"%PDF-1.4 plain text"), [])

    def test_fields_from_names(self):
        fields = fields_from_names(["a", "b"])
        self.assertEqual([f.name for f in fields], ["a", "b"])
        self.assertTrue(all(f.type == "text" for f in fields))


if __name__ == "__main__":
    unittest.main()
