"""
The expense form filled with the entered amounts: dashes for zero, columns
without amounts left out of the PDF but not of the spreadsheet, and the
receipt when the total is split.
"""

import io
from decimal import Decimal
from unittest import mock

from openpyxl import load_workbook
from reportlab import rl_config
from reportlab.platypus import Paragraph

from competition import expense_math
from competition import expenses
from competition.models import Expense
from competition.models import ExpenseDay
from competition.models import ExpenseSettings
from competition.tests.test_expenses import ExpensesTestCase

D = Decimal


class FilledFormTests(ExpensesTestCase):
    def setUp(self):
        super().setUp()
        self.invite(self.day1, self.anna, self.ben)
        self.invite(self.day2, self.anna)
        self.expense = Expense.objects.create(
            event=self.event,
            referee=self.anna,
            travel=D("12.50"),
            meals=D("8"),
            accommodation=D("0"),
        )
        ExpenseDay.objects.create(
            expense=self.expense, competition=self.day1, amount=D("30")
        )
        ExpenseDay.objects.create(
            expense=self.expense, competition=self.day2, amount=D("0")
        )

    def form(self):
        return expenses.build_form(self.event, include_address=True)

    def sheet(self):
        data = expenses.render_xlsx(self.form())
        return load_workbook(io.BytesIO(data)).active

    def pdf_text(self):
        old = rl_config.pageCompression
        rl_config.pageCompression = 0
        try:
            return expenses.render_pdf(self.form())
        finally:
            rl_config.pageCompression = old

    def test_people_carry_their_amounts(self):
        anna = next(p for p in self.form().people if p.referee == self.anna)
        ben = next(p for p in self.form().people if p.referee == self.ben)
        self.assertEqual(anna.travel, D("12.50"))
        self.assertEqual(anna.accommodation_meals, D("8"))
        self.assertEqual(anna.total, D("50.50"))
        self.assertEqual(
            anna.day_amounts, {self.day1.pk: D("30"), self.day2.pk: D("0")}
        )
        self.assertIsNone(ben.travel)
        self.assertIsNone(ben.total)

    def test_pdf_prints_entered_markup_as_text(self):
        self.anna.user.first_name = "<b>Anna &"
        self.anna.user.save()
        self.event.name = "Cup <Bern>"
        self.event.save()

        self.assertIn(b"Cup <Bern>", self.pdf_text())

    def test_pdf_embeds_a_font_with_the_letters_of_names(self):
        # The standard fonts of PDF have no Ł or ć.
        self.assertIn(b"+Inter-Regular", self.pdf_text())

    def test_xlsx_does_not_turn_names_into_formulas(self):
        self.anna.user.first_name = '=HYPERLINK("https://evil.example","x")'
        self.anna.user.save()
        self.event.name = "=1+1"
        self.event.save()

        sheet = self.sheet()

        cells = [c for row in sheet.iter_rows() for c in row if c.value]
        formulas = [c.value for c in cells if c.data_type == "f"]
        # Only the totals are formulas.
        self.assertTrue(formulas)
        self.assertTrue(all(f.startswith("=SUM(") for f in formulas), formulas)
        names = [c.value for c in cells if "HYPERLINK" in str(c.value)]
        self.assertEqual(len(names), 1)
        self.assertIn("=1+1", [c.value for c in cells])

    def test_xlsx_has_numbers_and_all_columns(self):
        sheet = self.sheet()
        row = next(r for r in sheet.iter_rows() if r[0].value == "Anna Arm")
        self.assertEqual([c.value for c in row[2:6]], [12.5, 8.0, 30.0, 0.0])
        self.assertIn(expense_math.DASH, row[5].number_format)
        ben = next(r for r in sheet.iter_rows() if r[0].value == "Ben Bein")
        self.assertIsNone(ben[2].value)
        header = next(r for r in sheet.iter_rows() if r[0].value == "Name")
        self.assertIn("Travel", [c.value for c in header])

    def test_pdf_leaves_out_columns_without_amounts(self):
        columns, days = expenses.pdf_columns(self.form())
        self.assertEqual(
            [key for key, _label in columns], ["travel", "accommodation_meals"]
        )
        self.assertEqual(days, [self.day1, self.day2])
        self.expense.travel = None
        self.expense.save()
        ExpenseDay.objects.filter(competition=self.day2).delete()
        columns, days = expenses.pdf_columns(self.form())
        self.assertEqual([key for key, _label in columns], ["accommodation_meals"])
        self.assertEqual(days, [self.day1])

    def test_blank_form_keeps_all_columns(self):
        Expense.objects.all().delete()
        form = self.form()
        self.assertFalse(form.has_entries)
        columns, days = expenses.pdf_columns(form)
        self.assertEqual(len(columns), 2)
        self.assertEqual(days, [self.day1, self.day2])
        self.assertTrue(expenses.render_pdf(form).startswith(b"%PDF"))

    def test_pdf_shows_dash_for_zero(self):
        # The embedded font writes the dash as a code of its own, so the
        # text of the cells is read from the paragraphs.
        with mock.patch("reportlab.platypus.Paragraph", wraps=Paragraph) as cell:
            data = self.pdf_text()
        self.assertIn(b"12.50", data)
        self.assertIn(expense_math.DASH, [call.args[0] for call in cell.call_args_list])

    def test_no_receipt_without_split(self):
        self.assertNotIn(b"Paid by", self.pdf_text())
        self.assertEqual(expenses.summary_lines(self.form()), [("Total", "50.50")])

    def test_split_adds_summary_and_receipt(self):
        ExpenseSettings.objects.create(event=self.event, split=3)
        form = self.form()
        lines = dict(expenses.summary_lines(form))
        self.assertEqual(lines["Share of each"], "17.00")
        self.assertEqual(lines["Rounding"], "+0.50")
        data = self.pdf_text()
        for label in (b"Paid by", b"Date", b"Signature"):
            self.assertIn(label, data)
        values = [c.value for row in self.sheet().iter_rows() for c in row]
        self.assertIn("Paid by", values)
        self.assertIn("17.00", values)
