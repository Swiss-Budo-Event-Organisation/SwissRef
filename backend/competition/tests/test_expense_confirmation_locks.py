"""Confirming expenses while the head referee saves the sheet (PostgreSQL)."""

from decimal import Decimal
from threading import Event as Signal
from threading import Thread

from django.contrib.contenttypes.models import ContentType
from django.db import connections
from django.db import transaction
from django.test import TransactionTestCase
from django.test import skipUnlessDBFeature

from competition import expense_actions
from competition.models import Expense
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user


@skipUnlessDBFeature("has_select_for_update")
class ConfirmationLockTests(TransactionTestCase):
    # Keeps the data the migrations create (licenses), here and for later tests.
    serialized_rollback = True

    def setUp(self):
        # Ids cached by earlier tests are gone once the tables were emptied.
        ContentType.objects.clear_cache()
        self.event = make_event()
        self.day = make_competition(self.event, make_user("invitor").referee)
        self.referee = make_user("anna").referee
        self.expense = Expense.objects.create(
            event=self.event,
            referee=self.referee,
            travel=Decimal("10"),
            status=Expense.Status.REQUESTED,
            head_confirmed_at=self.event.start,
        )

    def test_confirmation_waits_for_a_change_and_is_refused(self):
        seen = {"travel": Decimal("10"), "meals": None, "accommodation": None}
        seen["days"] = []
        outcome = []
        started = Signal()

        def confirm():
            try:
                expense = Expense.objects.get(pk=self.expense.pk)
                started.set()
                expense_actions.confirm_own(self.event, expense, seen)
                outcome.append("confirmed")
            except expense_actions.ExpensesOutdated:
                outcome.append("outdated")
            finally:
                connections.close_all()

        thread = Thread(target=confirm)
        with transaction.atomic():
            # The head referee has changed the row and not committed yet.
            Expense.objects.filter(pk=self.expense.pk).update(travel=Decimal("11"))
            thread.start()
            self.assertTrue(started.wait(5))
            thread.join(1)
            self.assertTrue(thread.is_alive(), "The confirmation did not wait.")
        thread.join(10)
        self.assertEqual(outcome, ["outdated"])
        self.expense.refresh_from_db()
        self.assertEqual(self.expense.status, Expense.Status.REQUESTED)
