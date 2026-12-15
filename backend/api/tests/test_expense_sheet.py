"""
The sheet where the expenses of all referees of an event are entered, and
the log of the entries.
"""

from datetime import timedelta
from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APITestCase

from competition.models import Application
from competition.models import Expense
from competition.models import ExpenseDay
from competition.models import ExpenseSettings
from competition.models import Invitation
from competition.models import InvitedReferee
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user

Role = InvitedReferee.Role


class SheetTestCase(APITestCase):
    def setUp(self):
        self.invitor = make_user("invitor")
        self.event = make_event()
        self.day1 = make_competition(self.event, self.invitor.referee)
        self.day2 = make_competition(
            self.event, self.invitor.referee, start=self.event.start + timedelta(days=1)
        )
        self.url = reverse("event-expenses", args=[self.event.pk])

    def invite_via_service(self, users, competition=None):
        competition = competition or self.day1
        invitation = Invitation.objects.create(competition=competition, subject="x")
        apps = []
        for user in users:
            application = Application.objects.create(
                user=user.referee,
                competition=competition,
                status=Application.Status.INVITED,
            )
            InvitedReferee.objects.create(
                invitation=invitation, application=application, role=Role.REFEREE
            )
            apps.append(application)
        invitation.sent = competition.event.start
        invitation.save()
        return apps


class SheetTests(SheetTestCase):
    def setUp(self):
        super().setUp()
        self.anna = make_user("anna", last_name="Arm")
        self.ben = make_user("ben", last_name="Bein")
        self.invite_via_service([self.anna, self.ben], self.day1)
        self.invite_via_service([self.anna], self.day2)
        self.client.force_authenticate(self.invitor)

    def test_forbidden_for_others(self):
        self.client.force_authenticate(self.anna)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(
            self.client.put(self.url, {"rows": []}, format="json").status_code, 403
        )
        self.assertEqual(
            self.client.get(
                reverse("event-expenses-log", args=[self.event.pk])
            ).status_code,
            403,
        )
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_get_lists_people_with_present_days(self):
        data = self.client.get(self.url).json()
        by_name = {r["name"]: r for r in data["rows"]}
        anna = by_name[self.anna.referee.name]
        ben = by_name[self.ben.referee.name]
        self.assertEqual(anna["present_days"], [self.day1.pk, self.day2.pk])
        self.assertEqual(ben["present_days"], [self.day1.pk])
        self.assertIsNone(anna["travel"])
        self.assertTrue(anna["iban_missing"])
        self.assertEqual(data["total"], "0.00")

    def save(self, **row):
        body = {"rows": [{"referee": self.anna.referee.pk, **row}]}
        return self.client.put(self.url, body, format="json")

    def test_put_saves_amounts_and_days(self):
        response = self.save(
            travel="12.50",
            meals="0",
            days=[{"competition": self.day1.pk, "amount": "30"}],
        )
        self.assertEqual(response.status_code, 200, response.content)
        expense = Expense.objects.get(referee=self.anna.referee)
        self.assertEqual(expense.travel, Decimal("12.50"))
        self.assertEqual(expense.meals, Decimal("0"))
        self.assertIsNone(expense.accommodation)
        self.assertEqual(expense.status, "draft")
        self.assertEqual(ExpenseDay.objects.get().amount, Decimal("30"))
        self.assertEqual(response.json()["total"], "42.50")

    def test_null_removes_a_day_and_keeps_others(self):
        self.save(
            days=[
                {"competition": self.day1.pk, "amount": "30"},
                {"competition": self.day2.pk, "amount": "20"},
            ]
        )
        self.save(days=[{"competition": self.day1.pk, "amount": None}])
        self.assertEqual(
            list(ExpenseDay.objects.values_list("competition", "amount")),
            [(self.day2.pk, Decimal("20"))],
        )

    def test_absent_day_is_refused(self):
        response = self.client.put(
            self.url,
            {
                "rows": [
                    {
                        "referee": self.ben.referee.pk,
                        "days": [{"competition": self.day2.pk, "amount": "5"}],
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ExpenseDay.objects.exists())

    def test_referee_off_the_form_is_refused(self):
        other = make_user("other")
        response = self.client.put(
            self.url, {"rows": [{"referee": other.referee.pk}]}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_split_and_share(self):
        self.save(travel="100")
        response = self.client.put(
            self.url, {"rows": [], "split": 3}, format="json"
        ).json()
        self.assertEqual(response["split"], 3)
        self.assertEqual(response["share"], "33.50")
        self.assertEqual(response["rounding"], "0.50")
        response = self.client.put(
            self.url, {"rows": [], "split": None}, format="json"
        ).json()
        self.assertIsNone(response["split"])
        self.assertEqual(ExpenseSettings.objects.get().split, None)

    def test_change_of_a_requested_row_asks_again(self):
        self.save(travel="10")
        expense = Expense.objects.get()
        expense.status = "confirmed"
        expense.referee_confirmed_at = expense.head_confirmed_at = expense.created
        expense.save()
        self.save(travel="11")
        expense.refresh_from_db()
        self.assertEqual(expense.status, "requested")
        self.assertIsNone(expense.referee_confirmed_at)
        # The same values again change nothing.
        before = expense.modified
        self.save(travel="11")
        expense.refresh_from_db()
        self.assertEqual(expense.modified, before)

    def test_negative_amount_is_refused(self):
        self.assertEqual(self.save(travel="-1").status_code, 400)

    def test_superuser_may(self):
        self.client.force_authenticate(make_superuser())
        self.assertEqual(self.client.get(self.url).status_code, 200)


class SheetQueryTests(SheetTestCase):
    def measure(self, count, name):
        """Count the queries of PUT, a second PUT and GET for a new event."""
        event = make_event(name)
        days = [
            make_competition(
                event, self.invitor.referee, start=event.start + timedelta(days=i)
            )
            for i in range(2)
        ]
        users = [make_user(f"{name}{i}", last_name=f"Q{i:03}") for i in range(count)]
        for day in days:
            self.invite_via_service(users, day)
        url = reverse("event-expenses", args=[event.pk])
        body = {
            "split": 2,
            "rows": [
                {
                    "referee": u.referee.pk,
                    "travel": "5",
                    "meals": "2",
                    "days": [{"competition": d.pk, "amount": "10"} for d in days],
                }
                for u in users
            ],
        }
        counts = []
        for method, data in (("put", body), ("put", body), ("get", None)):
            with CaptureQueriesContext(connection) as ctx:
                response = getattr(self.client, method)(url, data, format="json")
            self.assertEqual(response.status_code, 200, response.content)
            counts.append(len(ctx))
        return counts

    def test_queries_do_not_grow_with_the_number_of_referees(self):
        self.client.force_authenticate(self.invitor)
        self.measure(1, "warm")  # fills the content type cache
        self.assertEqual(self.measure(2, "few"), self.measure(15, "many"))


class SheetLogTests(SheetTestCase):
    def setUp(self):
        super().setUp()
        self.anna = make_user("anna", last_name="Arm")
        self.invite_via_service([self.anna])
        self.client.force_authenticate(self.invitor)
        self.client.put(
            self.url,
            {
                "split": 2,
                "rows": [
                    {
                        "referee": self.anna.referee.pk,
                        "travel": "9",
                        "days": [{"competition": self.day1.pk, "amount": "4"}],
                    }
                ],
            },
            format="json",
        )
        self.log_url = reverse("event-expenses-log", args=[self.event.pk])

    def test_entries_of_the_event_for_the_managers(self):
        data = self.client.get(self.log_url).json()
        kinds = {e["target"]["type"] for e in data["results"]}
        self.assertEqual(
            kinds,
            {
                "competition.expense",
                "competition.expenseday",
                "competition.expensesettings",
            },
        )
        self.assertTrue(
            all(e["actor"]["id"] == self.invitor.pk for e in data["results"])
        )
        self.assertIsNone(data["next_before"])

    def test_paging(self):
        first = self.client.get(self.log_url, {"limit": 1}).json()
        self.assertEqual(len(first["results"]), 1)
        self.assertIsNotNone(first["next_before"])
        second = self.client.get(
            self.log_url, {"limit": 1, "before": first["next_before"]}
        ).json()
        self.assertLess(second["results"][0]["id"], first["results"][0]["id"])
        self.assertEqual(self.client.get(self.log_url, {"limit": "x"}).status_code, 400)

    def test_other_events_are_not_shown(self):
        other = make_event("Other")
        make_competition(other, self.invitor.referee)
        url = reverse("event-expenses-log", args=[other.pk])
        self.assertEqual(self.client.get(url).json()["results"], [])

    def test_referees_cannot_read_the_log(self):
        self.client.force_authenticate(self.anna)
        self.assertEqual(self.client.get(self.log_url).status_code, 403)
