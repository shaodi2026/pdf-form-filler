"""PDF generation: structure, escaping, layout and pagination."""

import re
import tempfile
import unittest
from pathlib import Path

from pdf_form_filler.fields import Field
from pdf_form_filler.fill import build_pdf, fill_form, layout_pages


class TestBuildPdf(unittest.TestCase):
    def test_minimal_document_structure(self):
        data = build_pdf([[(56.0, 56.0, 11.0, False, "Hello")]])
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertTrue(data.rstrip().endswith(b"%%EOF"))
        self.assertIn(b"(Hello)", data)
        self.assertIn(b"/Type /Catalog", data)
        self.assertIn(b"/Count 1", data)

    def test_xref_offsets_point_at_objects(self):
        data = build_pdf([[(56.0, 56.0, 11.0, False, "Hello")]])
        for match in re.finditer(rb"(\d{10}) 00000 n", data):
            offset = int(match.group(1))
            self.assertRegex(data[offset:offset + 12], rb"\d+ 0 obj")

    def test_special_characters_are_escaped(self):
        data = build_pdf([[(56.0, 56.0, 11.0, False, "a(b)\\c")]])
        self.assertIn(rb"(a\(b\)\\c)", data)

    def test_empty_pages_still_produce_one_page(self):
        data = build_pdf([])
        self.assertIn(b"/Count 1", data)


class TestLayout(unittest.TestCase):
    def test_flow_layout_orders_labels_and_values(self):
        fields = [Field(name="name", label="Name"), Field(name="city", label="City")]
        pages = layout_pages(fields, {"name": "Alice", "city": "Oslo"}, title="Form")
        texts = [line[4] for line in pages[0]]
        self.assertEqual(texts[0], "Form")
        self.assertIn("Name:", texts)
        self.assertIn("Alice", texts)
        self.assertLess(texts.index("Name:"), texts.index("Alice"))
        self.assertLess(texts.index("Alice"), texts.index("City:"))

    def test_positioned_field_uses_its_coordinates(self):
        fields = [Field(name="code", label="Code", x=200, y=120)]
        pages = layout_pages(fields, {"code": "AB-1"})
        line = pages[0][0]
        self.assertEqual((line[0], line[1]), (200.0, 120.0))
        self.assertEqual(line[4], "Code: AB-1")

    def test_long_values_wrap(self):
        fields = [Field(name="note")]
        pages = layout_pages(fields, {"note": "word " * 60})
        value_lines = [l for l in pages[0] if l[4].startswith("word")]
        self.assertGreater(len(value_lines), 1)

    def test_many_fields_spill_to_second_page(self):
        fields = [Field(name=f"f{i}") for i in range(40)]
        row = {f"f{i}": f"value {i}" for i in range(40)}
        pages = layout_pages(fields, row)
        self.assertGreaterEqual(len(pages), 2)


class TestFillForm(unittest.TestCase):
    def test_writes_real_pdf_file(self):
        fields = [Field(name="name", label="Name"), Field(name="amount", label="Amount")]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "nested" / "filled.pdf"
            result = fill_form(
                fields, {"name": "Alice", "amount": "42.50"}, out, title="Notice"
            )
            self.assertTrue(out.exists())
            data = out.read_bytes()
            self.assertTrue(data.startswith(b"%PDF"))
            self.assertIn(b"(Alice)", data)
            self.assertIn(b"(42.50)", data)
            self.assertIn(b"(Notice)", data)
            self.assertEqual(result.pages, 1)
            self.assertEqual(result.replaced_chars, 0)

    def test_non_winansi_characters_are_replaced_and_counted(self):
        fields = [Field(name="name")]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "x.pdf"
            result = fill_form(fields, {"name": "Alice 中文"}, out)
            self.assertEqual(result.replaced_chars, 2)
            self.assertIn(b"(Alice ??)", out.read_bytes())

    def test_missing_value_renders_blank_not_crash(self):
        fields = [Field(name="name"), Field(name="note")]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "x.pdf"
            fill_form(fields, {"name": "Bob"}, out)
            self.assertIn(b"(Bob)", out.read_bytes())


if __name__ == "__main__":
    unittest.main()
