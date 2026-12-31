"""
Asking referees to confirm their expenses, their changes, their IBAN and the
confirmation by both sides.
"""

from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from api.tests.test_expense_sheet import SheetTestCase
from audit.models import LogEntry
from competition.models import Expense
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user

IBAN = "CH93 0076 2011 6238 5295 7"


def seen_amounts(row):
    """What the page sends along with a confirmation: the amounts it shows."""
    return {
        "travel": row["travel"],
        "meals": row["meals"],
        "accommodation": row["accommodation"],
        "days": [
            {"competition": int(pk), "amount": amount}
            for pk, amount in row["days"].items()
        ],
    }


class ConfirmationTests(SheetTestCase):
    def setUp(self):
        super().setUp()
        self.anna = make_user("anna", last_name="Arm")
        self.ben = make_user("ben", last_name="Bein")
        self.invite_via_service([self.anna, self.ben], self.day1)
        self.anna.referee.iban = IBAN
        self.anna.referee.save()
        self.client.force_authenticate(self.invitor)
        self.client.put(
            self.url,
            {
                "rows": [
                    {
                        "referee": u.referee.pk,
                        "travel": "10",
                        "meals": "5",
                        "days": [{"competition": self.day1.pk, "amount": "20"}],
                    }
                    for u in (self.anna, self.ben)
                ]
            },
            format="json",
        )
        self.request_url = reverse("event-expenses-request", args=[self.event.pk])
        self.mine = reverse("event-expenses-mine", args=[self.event.pk])
        self.confirm = reverse("event-expenses-mine-confirm", args=[self.event.pk])

    def ask(self, **body):
        body.setdefault("all", True)
        return self.client.post(self.request_url, body, format="json")

    def state(self, user):
        return Expense.objects.get(referee=user.referee)

    def seen(self):
        """The amounts the logged in referee has in front of them."""
        return seen_amounts(self.client.get(self.mine).json())

    def post_confirm(self, seen=None):
        return self.client.post(self.confirm, seen or self.seen(), format="json")

    def patch_mine(self, body, seen=None):
        body = {**body, "seen": seen or self.seen()}
        return self.client.patch(self.mine, body, format="json")

    def head_changes(self, **row):
        """The head referee changes anna's row on the sheet."""
        self.client.force_authenticate(self.invitor)
        row["referee"] = self.anna.referee.pk
        response = self.client.put(self.url, {"rows": [row]}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.client.force_authenticate(self.anna)

    def head_seen(self):
        """The amounts of anna's row, as the sheet shows them to the invitor."""
        rows = self.client.get(self.url).json()["rows"]
        row = next(r for r in rows if r["referee"] == self.anna.referee.pk)
        return seen_amounts(row)

    def assert_outdated(self, response):
        self.assertEqual(response.status_code, 409, response.content)
        self.assertIn("amounts have changed", response.json()["detail"])
        state = self.state(self.anna)
        self.assertEqual(state.status, "requested")
        self.assertIsNone(state.referee_confirmed_at)

    def test_confirming_outdated_amounts_is_refused(self):
        self.ask()
        self.client.force_authenticate(self.anna)
        for change in (
            {"travel": "11"},
            {"meals": None},
            {"accommodation": "1"},
            {"days": [{"competition": self.day1.pk, "amount": "20.01"}]},
            {"days": [{"competition": self.day1.pk, "amount": None}]},
        ):
            with self.subTest(change=change):
                seen = self.seen()
                self.head_changes(**change)
                self.assert_outdated(self.post_confirm(seen))
                # The new amounts can be confirmed.
                self.assertEqual(self.post_confirm().status_code, 200)
                self.client.force_authenticate(self.invitor)
                reopen = reverse(
                    "event-expenses-reopen",
                    args=[self.event.pk, self.anna.referee.pk],
                )
                self.assertEqual(self.client.post(reopen).status_code, 200)
                self.client.force_authenticate(self.anna)

    def test_confirming_without_amounts_is_refused(self):
        # A page opened before the amounts were sent along.
        self.ask()
        self.client.force_authenticate(self.anna)
        self.assert_outdated(self.client.post(self.confirm))
        self.assert_outdated(
            self.client.patch(self.mine, {"meals": "7"}, format="json")
        )
        self.assertEqual(self.state(self.anna).meals, Decimal("5"))

    def test_confirming_needs_every_amount(self):
        self.ask()
        self.client.force_authenticate(self.anna)
        seen = self.seen()
        del seen["meals"]
        self.assertEqual(self.post_confirm(seen).status_code, 400)
        self.assert_outdated(self.post_confirm({**self.seen(), "days": []}))

    def test_saving_a_change_of_outdated_amounts_is_refused(self):
        # Saving also confirms the other amounts, so they have to be current.
        self.ask()
        self.client.force_authenticate(self.anna)
        seen = self.seen()
        self.head_changes(travel="11")
        self.assert_outdated(self.patch_mine({"meals": "7"}, seen))
        self.assertEqual(self.state(self.anna).meals, Decimal("5"))

    def test_referee_sees_nothing_before_the_request(self):
        self.client.force_authenticate(self.anna)
        self.assertEqual(self.client.get(self.mine).status_code, 403)
        self.assertEqual(self.client.post(self.confirm).status_code, 403)

    def test_request_marks_rows_and_locks_fields(self):
        response = self.ask(
            locked_fields=["travel", f"day:{self.day1.pk}"], ask_iban=True
        )
        self.assertEqual(response.status_code, 200, response.content)
        anna, ben = self.state(self.anna), self.state(self.ben)
        self.assertEqual(anna.status, "requested")
        self.assertEqual(anna.locked_fields, [f"day:{self.day1.pk}", "travel"])
        # Only referees without an IBAN are asked for it.
        self.assertFalse(anna.iban_requested)
        self.assertTrue(ben.iban_requested)

    def test_request_for_some_referees_only(self):
        self.ask(all=False, referees=[self.ben.referee.pk])
        self.assertEqual(self.state(self.anna).status, "draft")
        self.assertEqual(self.state(self.ben).status, "requested")
        self.assertEqual(self.ask(all=False, referees=[9999]).status_code, 400)
        self.assertEqual(self.ask(all=False).status_code, 400)

    def test_request_needs_rights_and_known_fields(self):
        self.assertEqual(self.ask(locked_fields=["iban"]).status_code, 400)
        self.client.force_authenticate(self.anna)
        self.assertEqual(self.ask().status_code, 403)

    def test_confirming_answers_only_to_post(self):
        self.ask()
        self.client.force_authenticate(self.anna)
        for method in ("get", "patch", "put", "delete"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(self.confirm)
                self.assertEqual(response.status_code, 405)

    def test_referee_confirms_unchanged_and_locks_the_row(self):
        self.ask()
        self.client.force_authenticate(self.anna)
        data = self.client.get(self.mine).json()
        self.assertEqual(data["travel"], "10.00")
        self.assertEqual(data["status"], "requested")
        response = self.post_confirm()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "confirmed")
        # A confirmed row is closed.
        self.assertEqual(self.post_confirm().status_code, 400)
        self.assertEqual(
            self.patch_mine({"travel": "1"}).status_code,
            400,
        )

    def test_change_needs_the_head_referee(self):
        self.ask(locked_fields=["travel"])
        self.client.force_authenticate(self.anna)
        response = self.patch_mine({"meals": "7"})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "referee_changed")
        self.assertEqual(self.state(self.anna).meals, Decimal("7"))
        self.client.force_authenticate(self.invitor)
        url = reverse(
            "event-expenses-confirm", args=[self.event.pk, self.anna.referee.pk]
        )
        seen = self.head_seen()
        response = self.client.post(url, seen, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.state(self.anna).status, "confirmed")
        # Nothing left to confirm.
        self.assertEqual(self.client.post(url, seen, format="json").status_code, 400)

    def test_head_referee_cannot_confirm_outdated_amounts(self):
        self.ask()
        self.client.force_authenticate(self.anna)
        self.patch_mine({"meals": "7"})
        self.client.force_authenticate(self.invitor)
        seen = self.head_seen()
        # The referee changes their row again after the sheet was loaded.
        self.client.force_authenticate(self.anna)
        self.assertEqual(self.patch_mine({"meals": "70"}).status_code, 200)
        self.client.force_authenticate(self.invitor)
        url = reverse(
            "event-expenses-confirm", args=[self.event.pk, self.anna.referee.pk]
        )
        response = self.client.post(url, seen, format="json")
        self.assertEqual(response.status_code, 409, response.content)
        # So does a page opened before the amounts were sent along.
        self.assertEqual(self.client.post(url).status_code, 409)
        self.assertEqual(self.state(self.anna).status, "referee_changed")
        response = self.client.post(url, self.head_seen(), format="json")
        self.assertEqual(response.status_code, 200, response.content)

    def test_locked_fields_cannot_change(self):
        self.ask(locked_fields=["travel", f"day:{self.day1.pk}"])
        self.client.force_authenticate(self.anna)
        for body in (
            {"travel": "99"},
            {"days": [{"competition": self.day1.pk, "amount": "99"}]},
        ):
            with self.subTest(body=body):
                response = self.patch_mine(body)
                self.assertEqual(response.status_code, 400)
        # The same value is no change.
        response = self.patch_mine({"travel": "10"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "requested")

    def test_referee_cannot_use_absent_days(self):
        self.ask()
        self.client.force_authenticate(self.anna)
        response = self.patch_mine(
            {"days": [{"competition": self.day2.pk, "amount": "5"}]}
        )
        self.assertEqual(response.status_code, 400)

    def test_iban_is_asked_for_and_needed_to_confirm(self):
        self.ask(ask_iban=True)
        self.client.force_authenticate(self.ben)
        self.assertTrue(self.client.get(self.mine).json()["iban_requested"])
        self.assertEqual(self.post_confirm().status_code, 400)
        # The IBAN is not checked, only saved as typed.
        ok = self.patch_mine({"iban": "CH00 as typed"})
        self.assertEqual(ok.status_code, 200, ok.content)
        self.ben.referee.refresh_from_db()
        self.assertEqual(self.ben.referee.iban, "CH00 as typed")
        self.assertEqual(self.post_confirm().status_code, 200)

    def test_iban_only_when_asked(self):
        self.ask()
        self.client.force_authenticate(self.ben)
        response = self.patch_mine({"iban": IBAN})
        self.assertEqual(response.status_code, 400)

    def test_head_referee_change_asks_again_and_reopen(self):
        self.ask()
        self.client.force_authenticate(self.anna)
        self.post_confirm()
        self.client.force_authenticate(self.invitor)
        reopen = reverse(
            "event-expenses-reopen", args=[self.event.pk, self.anna.referee.pk]
        )
        self.assertEqual(self.client.post(reopen).status_code, 200)
        self.assertEqual(self.state(self.anna).status, "requested")
        self.assertEqual(self.client.post(reopen).status_code, 400)
        # A change on the sheet asks again too.
        self.client.force_authenticate(self.anna)
        self.post_confirm()
        self.client.force_authenticate(self.invitor)
        self.client.put(
            self.url,
            {"rows": [{"referee": self.anna.referee.pk, "travel": "11"}]},
            format="json",
        )
        self.assertEqual(self.state(self.anna).status, "requested")

    def test_referee_change_of_a_day_and_cost_is_stored(self):
        self.ask()
        self.client.force_authenticate(self.anna)
        response = self.patch_mine(
            {
                "travel": "11,5".replace(",", "."),
                "meals": None,
                "days": [{"competition": self.day1.pk, "amount": "25.5"}],
            }
        )
        self.assertEqual(response.status_code, 200, response.content)
        expense = Expense.objects.get(referee=self.anna.referee)
        self.assertEqual(expense.travel, Decimal("11.5"))
        self.assertIsNone(expense.meals)
        self.assertEqual(expense.days.get().amount, Decimal("25.5"))
        self.assertEqual(expense.status, "referee_changed")
        mine = self.client.get(self.mine).json()
        self.assertEqual(mine["days"][str(self.day1.pk)], "25.50")

    def test_referee_can_fill_a_day_without_amount(self):
        from competition.models import ExpenseDay

        ExpenseDay.objects.filter(expense__referee=self.anna.referee).delete()
        self.ask()
        self.client.force_authenticate(self.anna)
        response = self.patch_mine(
            {"days": [{"competition": self.day1.pk, "amount": "9"}]}
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            list(
                ExpenseDay.objects.filter(
                    expense__referee=self.anna.referee
                ).values_list("amount", flat=True)
            ),
            [Decimal("9")],
        )
        self.assertEqual(self.state(self.anna).status, "referee_changed")

    def test_steps_are_logged_and_visible_to_managers(self):
        self.ask()
        self.client.force_authenticate(self.anna)
        self.post_confirm()
        self.client.force_authenticate(self.invitor)
        entries = self.client.get(
            reverse("event-expenses-log", args=[self.event.pk]), {"limit": 100}
        ).json()["results"]
        statuses = [
            c["new"]
            for e in entries
            for c in e["changes"]
            if c["field"] == "status" and e["actor"]["id"] == self.anna.pk
        ]
        self.assertIn("Confirmed", statuses)
        self.assertTrue(LogEntry.objects.filter(actor=self.anna).exists())

    def test_only_the_own_row_is_reachable(self):
        self.ask()
        self.client.force_authenticate(self.anna)
        self.assertEqual(
            self.client.get(self.mine).json()["referee"], self.anna.referee.pk
        )
        url = reverse(
            "event-expenses-confirm", args=[self.event.pk, self.ben.referee.pk]
        )
        self.assertEqual(self.client.post(url).status_code, 403)


class ConfirmationQueryTests(SheetTestCase):
    def measure(self, count, name):
        event = make_event(name)
        day = make_competition(event, self.invitor.referee)
        users = [make_user(f"{name}{i}", last_name=f"Q{i:03}") for i in range(count)]
        self.invite_via_service(users, day)
        self.client.force_authenticate(self.invitor)
        self.client.put(
            reverse("event-expenses", args=[event.pk]),
            {
                "rows": [
                    {
                        "referee": u.referee.pk,
                        "travel": "5",
                        "days": [{"competition": day.pk, "amount": "7"}],
                    }
                    for u in users
                ]
            },
            format="json",
        )
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.post(
                reverse("event-expenses-request", args=[event.pk]),
                {"all": True, "ask_iban": True, "locked_fields": ["travel"]},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.content)
        asked = len(ctx)
        self.client.force_authenticate(users[0])
        counts = [asked]
        seen = {
            "travel": "5",
            "meals": None,
            "accommodation": None,
            "days": [{"competition": day.pk, "amount": "7"}],
        }
        for method, url, body in (
            ("get", "event-expenses-mine", None),
            ("patch", "event-expenses-mine", {"meals": "1", "seen": seen}),
            ("post", "event-expenses-mine-confirm", {**seen, "meals": "1"}),
        ):
            with CaptureQueriesContext(connection) as ctx:
                response = getattr(self.client, method)(
                    reverse(url, args=[event.pk]), body, format="json"
                )
            self.assertIn(response.status_code, (200, 400), response.content)
            counts.append(len(ctx))
        self.client.force_authenticate(self.invitor)
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.post(
                reverse("event-expenses-confirm", args=[event.pk, users[0].referee.pk]),
                {**seen, "meals": "1"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.content)
        counts.append(len(ctx))
        return counts

    def test_queries_do_not_grow_with_the_number_of_referees(self):
        self.measure(1, "warm")
        self.assertEqual(self.measure(2, "few"), self.measure(15, "many"))


class DashboardTests(SheetTestCase):
    def setUp(self):
        super().setUp()
        self.anna = make_user("anna", last_name="Arm")
        self.invite_via_service([self.anna], self.day1)
        self.client.force_authenticate(self.invitor)
        self.client.put(
            self.url,
            {"rows": [{"referee": self.anna.referee.pk, "travel": "5"}]},
            format="json",
        )

    def actions(self, user):
        self.client.force_authenticate(user)
        return self.client.get(reverse("dashboard")).json()["actions"]

    def test_task_follows_the_status(self):
        self.assertEqual(self.actions(self.anna)["expenses_to_confirm"], [])
        self.client.force_authenticate(self.invitor)
        self.client.post(
            reverse("event-expenses-request", args=[self.event.pk]),
            {"all": True},
            format="json",
        )
        tasks = self.actions(self.anna)["expenses_to_confirm"]
        self.assertEqual([t["event"] for t in tasks], [self.event.pk])
        self.assertEqual(self.actions(self.invitor)["expenses_to_confirm"], [])
        self.client.force_authenticate(self.anna)
        mine = reverse("event-expenses-mine", args=[self.event.pk])
        seen = seen_amounts(self.client.get(mine).json())
        self.client.patch(mine, {"travel": "6", "seen": seen}, format="json")
        # Changed: now the head referee's turn.
        self.assertEqual(self.actions(self.anna)["expenses_to_confirm"], [])
        review = self.actions(self.invitor)["expenses_to_review"]
        self.assertEqual(
            [(r["event"], r["changed"]) for r in review], [(self.event.pk, 1)]
        )
        self.assertEqual(self.actions(self.anna)["expenses_to_review"], [])
