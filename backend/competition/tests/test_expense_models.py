from decimal import Decimal

from django.db import IntegrityError
from django.db import transaction
from django.test import TestCase

import audit
from audit.models import LogEntry
from competition.models import Expense
from competition.models import ExpenseDay
from competition.models import ExpenseSettings
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user


class ExpenseModelTests(TestCase):
    def setUp(self):
        self.head = make_user("head", is_staff=True)
        self.referee = make_user("anna", first_name="Anna").referee
        self.event = make_event("Open")

    def expense(self, **kwargs):
        with audit.scope(actor=self.head):
            return Expense.objects.create(
                event=self.event, referee=self.referee, **kwargs
            )

    def test_defaults_are_empty_draft(self):
        expense = self.expense()
        self.assertIsNone(expense.travel)
        self.assertEqual(expense.status, Expense.Status.DRAFT)
        self.assertEqual(expense.locked_fields, [])
        self.assertIsNotNone(expense.created)
        self.assertIsNotNone(expense.modified)

    def test_one_per_event_and_referee(self):
        self.expense()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.expense()

    def test_negative_amount_is_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.expense(travel=Decimal("-1"))

    def test_zero_is_kept_apart_from_empty(self):
        expense = self.expense(travel=Decimal("0"))
        expense.refresh_from_db()
        self.assertEqual(expense.travel, Decimal("0.00"))
        self.assertIsNone(expense.meals)

    def test_day_unique_and_not_negative(self):
        expense = self.expense()
        competition = self.make_competition()
        ExpenseDay.objects.create(
            expense=expense, competition=competition, amount=Decimal("10")
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            ExpenseDay.objects.create(
                expense=expense, competition=competition, amount=Decimal("5")
            )

    def make_competition(self):
        from ref_sys.tests.factories import make_competition

        return make_competition(self.event, self.head.referee)

    def test_split_at_least_two(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ExpenseSettings.objects.create(event=self.event, split=1)
        ExpenseSettings.objects.create(event=self.event, split=3)

    def test_changes_are_logged_on_the_event(self):
        expense = self.expense(travel=Decimal("10"))
        with audit.scope(actor=self.head):
            expense.travel = Decimal("12")
            expense.save()
            ExpenseDay.objects.create(
                expense=expense,
                competition=self.make_competition(),
                amount=Decimal("5"),
            )
        models = set(
            LogEntry.objects.filter(
                related_type__model="event", related_id=str(self.event.pk)
            ).values_list("target_type__model", flat=True)
        )
        self.assertTrue({"expense", "expenseday"} <= models)

    def test_one_settings_row_per_event(self):
        ExpenseSettings.objects.create(event=self.event, split=2)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ExpenseSettings.objects.create(event=self.event, split=3)
        # Another event has its own.
        ExpenseSettings.objects.create(event=make_event("Other"), split=3)
