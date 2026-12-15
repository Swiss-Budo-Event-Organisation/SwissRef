from decimal import Decimal

from django.test import SimpleTestCase
from django.test import TestCase

from competition import expenses
from competition.expense_serializers import OwnSerializer
from competition.expense_serializers import RequestSerializer
from competition.expense_serializers import SheetSerializer
from competition.expense_serializers import valid_iban
from competition.models import Expense
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user

IBAN = "CH93 0076 2011 6238 5295 7"


class AccessTests(TestCase):
    def setUp(self):
        self.invitor = make_user("invitor")
        self.anna = make_user("anna")
        self.event = make_event()
        make_competition(self.event, self.invitor.referee)

    def test_who_manages(self):
        self.assertTrue(expenses.can_manage(self.invitor, self.event))
        self.assertTrue(expenses.can_manage(make_superuser(), self.event))
        self.assertFalse(expenses.can_manage(self.anna, self.event))

    def test_referee_sees_own_row_only_once_requested(self):
        expense = Expense.objects.create(event=self.event, referee=self.anna.referee)
        self.assertIsNone(expenses.own_expense(self.anna, self.event))
        expense.status = Expense.Status.REQUESTED
        expense.save()
        self.assertEqual(expenses.own_expense(self.anna, self.event), expense)
        self.assertIsNone(expenses.own_expense(self.invitor, self.event))

    def test_inactive_user_has_nothing(self):
        Expense.objects.create(
            event=self.event, referee=self.anna.referee, status="requested"
        )
        self.anna.is_active = False
        self.assertIsNone(expenses.own_expense(self.anna, self.event))


class SerializerTests(SimpleTestCase):
    def test_iban_checksum(self):
        self.assertTrue(valid_iban(IBAN))
        self.assertTrue(valid_iban(IBAN.replace(" ", "").lower()))
        self.assertFalse(valid_iban("CH93 0076 2011 6238 5295 8"))
        self.assertFalse(valid_iban("nonsense"))

    def test_sheet(self):
        data = {
            "split": 3,
            "rows": [
                {
                    "referee": 1,
                    "travel": "10.50",
                    "meals": None,
                    "days": [{"competition": 5, "amount": "0"}],
                }
            ],
        }
        serializer = SheetSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        row = serializer.validated_data["rows"][0]
        self.assertEqual(row["travel"], Decimal("10.50"))
        self.assertIsNone(row["meals"])
        self.assertEqual(row["days"][0]["amount"], Decimal("0"))

    def test_sheet_refuses_negative_split_one_and_doubles(self):
        for data in (
            {"rows": [{"referee": 1, "travel": "-1"}]},
            {"rows": [], "split": 1},
            {"rows": [{"referee": 1}, {"referee": 1}]},
            {"rows": [{"referee": 1, "days": [{"competition": 2, "amount": 1}] * 2}]},
            {"rows": [{"referee": 1, "meals": "1.234"}]},
        ):
            with self.subTest(data=data):
                self.assertFalse(SheetSerializer(data=data).is_valid())

    def test_request(self):
        good = RequestSerializer(
            data={"all": True, "locked_fields": ["travel", "day:4"], "ask_iban": True}
        )
        self.assertTrue(good.is_valid(), good.errors)
        for data in (
            {},
            {"all": True, "referees": [1]},
            {"all": True, "locked_fields": ["iban"]},
            {"all": True, "locked_fields": ["day:x"]},
        ):
            with self.subTest(data=data):
                self.assertFalse(RequestSerializer(data=data).is_valid())

    def test_own_iban_is_checked_and_grouped(self):
        ok = OwnSerializer(data={"iban": "ch9300762011623852957"})
        self.assertTrue(ok.is_valid(), ok.errors)
        self.assertEqual(ok.validated_data["iban"], IBAN)
        self.assertFalse(OwnSerializer(data={"iban": "CH00"}).is_valid())
