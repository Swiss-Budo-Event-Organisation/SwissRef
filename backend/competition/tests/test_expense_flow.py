from decimal import Decimal

from django.test import SimpleTestCase
from django.test import TestCase

from competition import expense_flow as flow
from competition.expense_math import combined
from competition.expense_math import display
from competition.expense_math import grand_total
from competition.expense_math import rounding_difference
from competition.expense_math import row_total
from competition.expense_math import share
from competition.models import Expense
from competition.models import ExpenseDay
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user

D = Decimal


class MathTests(SimpleTestCase):
    def test_share_rounds_to_half_francs(self):
        self.assertEqual(share(D("100"), 3), D("33.50"))
        self.assertEqual(share(D("100"), 4), D("25.00"))
        self.assertEqual(share(D("10.25"), 2), D("5.00"))
        self.assertEqual(share(D("10.75"), 2), D("5.50"))  # 5.375 -> 5.5

    def test_halves_round_up(self):
        self.assertEqual(share(D("1.25"), 2), D("0.50"))  # 0.625 -> 0.5
        self.assertEqual(share(D("1.5"), 2), D("1.00"))  # 0.75 -> 1.0

    def test_no_split_leaves_the_total(self):
        self.assertEqual(share(D("12.30"), None), D("12.30"))
        self.assertEqual(rounding_difference(D("12.30"), None), 0)

    def test_rounding_difference(self):
        self.assertEqual(rounding_difference(D("100"), 3), D("0.50"))

    def test_combined(self):
        self.assertIsNone(combined(None, None))
        self.assertEqual(combined(D("5"), None), D("5"))
        self.assertEqual(combined(D("5"), D("2.5")), D("7.5"))

    def test_display(self):
        self.assertEqual(display(None), "")
        self.assertEqual(display(D("0")), "\N{EN DASH}")
        self.assertEqual(display(D("3.5")), "3.50")


class TotalTests(TestCase):
    def test_totals_ignore_empty_and_add_days(self):
        user = make_user("anna")
        event = make_event("Open")
        competition = make_competition(event, user.referee)
        expense = Expense.objects.create(
            event=event, referee=user.referee, travel=D("10"), meals=D("0")
        )
        ExpenseDay.objects.create(
            expense=expense, competition=competition, amount=D("5.5")
        )
        expense = Expense.objects.prefetch_related("days").get(pk=expense.pk)
        self.assertEqual(row_total(expense), D("15.5"))
        self.assertEqual(grand_total([expense, expense]), D("31"))


class FlowTests(SimpleTestCase):
    def requested(self, **kwargs):
        expense = Expense(**kwargs)
        return flow.request_confirmation(expense, ["travel"], ask_iban=True)

    def test_request(self):
        expense = self.requested()
        self.assertEqual(expense.status, "requested")
        self.assertEqual(expense.locked_fields, ["travel"])
        self.assertTrue(expense.iban_requested)
        self.assertIsNotNone(expense.head_confirmed_at)

    def test_referee_confirms_unchanged(self):
        expense = flow.referee_confirm(self.requested())
        self.assertEqual(expense.status, "confirmed")

    def test_referee_change_needs_head_confirmation(self):
        expense = flow.referee_changed(self.requested(), {"meals"})
        self.assertEqual(expense.status, "referee_changed")
        self.assertIsNone(expense.head_confirmed_at)
        self.assertIsNotNone(expense.referee_confirmed_at)
        flow.head_confirm(expense)
        self.assertEqual(expense.status, "confirmed")

    def test_locked_field_is_refused(self):
        with self.assertRaises(flow.ExpenseFlowError):
            flow.referee_changed(self.requested(), {"travel"})

    def test_draft_and_confirmed_rows_are_closed_to_the_referee(self):
        with self.assertRaises(flow.ExpenseFlowError):
            flow.referee_changed(Expense(), {"meals"})
        confirmed = flow.referee_confirm(self.requested())
        with self.assertRaises(flow.ExpenseFlowError):
            flow.referee_changed(confirmed, {"meals"})
        with self.assertRaises(flow.ExpenseFlowError):
            flow.referee_confirm(confirmed)

    def test_head_confirm_only_after_a_referee_change(self):
        with self.assertRaises(flow.ExpenseFlowError):
            flow.head_confirm(self.requested())

    def test_manager_change_asks_again_but_keeps_drafts(self):
        draft = flow.manager_changed(Expense())
        self.assertEqual(draft.status, "draft")
        expense = flow.referee_confirm(self.requested())
        flow.manager_changed(expense)
        self.assertEqual(expense.status, "requested")
        self.assertIsNone(expense.referee_confirmed_at)

    def test_reopen(self):
        expense = flow.referee_confirm(self.requested())
        flow.reopen(expense)
        self.assertEqual(expense.status, "requested")
        with self.assertRaises(flow.ExpenseFlowError):
            flow.reopen(expense)

    def test_negative_amount(self):
        with self.assertRaises(flow.ExpenseFlowError):
            flow.check_amount(D("-1"))
        self.assertIsNone(flow.check_amount(None))
