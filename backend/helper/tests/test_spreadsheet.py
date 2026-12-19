from django.test import SimpleTestCase
from openpyxl import Workbook

from helper.spreadsheet import csv_text
from helper.spreadsheet import set_text


class TestCsvText(SimpleTestCase):
    def test_text_that_could_be_a_formula_gets_an_apostrophe(self):
        for text in ("=1+1", "+49", "-1", "@SUM(A1)", "\tcmd", "\rcmd"):
            with self.subTest(text=text):
                self.assertEqual(csv_text(text), f"'{text}")

    def test_other_values_stay(self):
        for value in ("Anna Arm", "", "1.2.2027", None, 5):
            with self.subTest(value=value):
                self.assertEqual(csv_text(value), value)


class TestSetText(SimpleTestCase):
    def test_a_formula_is_written_as_text(self):
        cell = Workbook().active["A1"]

        set_text(cell, '=HYPERLINK("https://evil.example")')

        self.assertEqual(cell.data_type, "s")
        self.assertEqual(cell.value, '=HYPERLINK("https://evil.example")')

    def test_plain_text(self):
        cell = Workbook().active["A1"]

        set_text(cell, "Anna Arm")

        self.assertEqual((cell.data_type, cell.value), ("s", "Anna Arm"))
