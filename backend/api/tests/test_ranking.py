"""The ranking of the referees: order, shared positions, filters, queries."""

from datetime import date
from datetime import datetime
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import Group
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from competition.models import Application
from competition.models import CompetitionCategory
from competition.models import Event
from competition.models import Grade
from competition.ranking import Period
from competition.ranking import period_days
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user

NOW = timezone.make_aware(datetime(2027, 6, 15, 12, 0))


class RankingTestCase(APITestCase):
    def setUp(self):
        patcher = mock.patch("django.utils.timezone.now", return_value=NOW)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.viewer = make_user("viewer")
        self.anna = self.referee("anna", "Anna", "Ames")
        self.bert = self.referee("bert", "Bert", "Bell")
        self.cleo = self.referee("cleo", "Cleo", "Cole")
        self.dora = self.referee("dora", "Dora", "Dunn")
        self.viewer = self.join(self.viewer, "Detailed Ranking Viewer")
        self.client.force_authenticate(self.viewer)

    def join(self, user, group):
        """Add the user to the group, fresh so no permissions are cached."""
        user.groups.add(Group.objects.get(name=group))
        return User.objects.get(pk=user.pk)

    def referee(self, username, first, last):
        return make_user(username, first_name=first, last_name=last).referee

    def event(self, name, start=None, categories=("National",)):
        start = start or NOW - timedelta(days=30)
        event = make_event(name, start=start)
        make_competition(event, self.viewer.referee, category_names=categories)
        return event

    def attend(self, event, referee, status=Application.Status.PARTICIPATED):
        Application.objects.update_or_create(
            competition=event.competitions.get(),
            user=referee,
            defaults={"status": status},
        )

    def grade(self, event, referee, value):
        """Give the grade to a referee who attended the event."""
        self.attend(event, referee)
        return Grade.objects.create(event=event, referee=referee, grade=value)

    def get(self, **params):
        response = self.client.get(reverse("ranking"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response.data

    def rows(self, **params):
        return [
            (r["position"], r["name"], r["events"], r["average"])
            for r in self.get(**params)["referees"]
        ]

    def names(self, **params):
        return [row[1] for row in self.rows(**params)]


class TestOrder(RankingTestCase):
    def test_higher_average_then_more_events_rank_higher(self):
        first, second = self.event("One"), self.event("Two")
        self.grade(first, self.anna, "8.00")
        self.grade(first, self.bert, "9.00")
        self.grade(first, self.cleo, "8.00")
        self.grade(second, self.cleo, "8.00")

        self.assertEqual(
            self.rows(),
            [
                (1, "Bert Bell", 1, "9.0"),
                (2, "Cleo Cole", 2, "8.0"),
                (3, "Anna Ames", 1, "8.0"),
            ],
        )

    def test_equal_referees_share_a_position_and_the_next_is_skipped(self):
        event = self.event("One")
        self.grade(event, self.anna, "9.00")
        self.grade(event, self.bert, "9.00")
        self.grade(event, self.cleo, "8.00")
        self.grade(event, self.dora, "9.50")

        self.assertEqual([row[0] for row in self.rows()], [1, 2, 2, 4])

    def test_averages_are_compared_with_one_decimal(self):
        first, second = self.event("One"), self.event("Two")
        # Anna's 8.24 and Bert's 8.15 are both 8.2, so Bert's two events count.
        self.grade(first, self.anna, "8.24")
        self.grade(first, self.bert, "8.15")
        self.grade(second, self.bert, "8.15")
        self.grade(first, self.cleo, "8.25")

        self.assertEqual(
            self.rows(),
            [
                (1, "Cleo Cole", 1, "8.3"),
                (2, "Bert Bell", 2, "8.2"),
                (3, "Anna Ames", 1, "8.2"),
            ],
        )


class TestWhatCounts(RankingTestCase):
    def test_attendees_without_a_grade_share_the_last_place(self):
        event = self.event("One")
        self.grade(event, self.cleo, "8.00")
        self.attend(event, self.anna)
        self.attend(event, self.bert)

        self.assertEqual(
            self.rows(),
            [
                (1, "Cleo Cole", 1, "8.0"),
                (2, "Anna Ames", 0, None),
                (2, "Bert Bell", 0, None),
            ],
        )

    def test_a_grade_without_recorded_attendance_does_not_count(self):
        attended, missed = self.event("One"), self.event("Two")
        self.grade(attended, self.anna, "8.00")
        Grade.objects.create(event=missed, referee=self.anna, grade="10.00")
        Grade.objects.create(event=missed, referee=self.bert, grade="9.00")

        self.assertEqual(self.rows(), [(1, "Anna Ames", 1, "8.0")])

    def test_only_a_recorded_attendance_lists_a_referee(self):
        event = self.event("One")
        self.attend(event, self.anna, Application.Status.NOSHOW)
        self.attend(event, self.bert, Application.Status.INVITED)
        self.attend(event, self.cleo, Application.Status.CANCELLED)

        self.assertEqual(self.rows(), [])

    def test_attendance_counts_only_within_the_period_and_categories(self):
        CompetitionCategory.objects.create(name="Other")
        national = CompetitionCategory.objects.get(name="National")
        self.attend(self.event("Counts"), self.anna)
        self.attend(self.event("Other", categories=("Other",)), self.bert)
        self.attend(self.event("Old", start=NOW - timedelta(days=800)), self.cleo)
        deleted = self.event("Gone")
        self.attend(deleted, self.dora)
        Event.objects.filter(pk=deleted.pk).update(status=Event.Status.DELETED)

        self.assertEqual(self.names(category=national.pk), ["Anna Ames"])
        self.assertEqual(self.names(), ["Anna Ames", "Bert Bell"])

    def test_notes_exam_and_deleted_grades_do_not_count(self):
        event = self.event("One")
        for referee in (self.anna, self.bert, self.cleo):
            self.attend(event, referee)
        Grade.objects.create(event=event, referee=self.anna, admin_note="note")
        Grade.objects.create(referee=self.bert, grade="8.00")  # exam, no event
        self.grade(event, self.cleo, "8.00").soft_delete()

        self.assertEqual([row[2] for row in self.rows()], [0, 0, 0])

    def test_deleted_events_do_not_count_but_archived_ones_do(self):
        deleted, archived = self.event("Gone"), self.event("Past")
        self.grade(deleted, self.anna, "9.00")
        self.grade(archived, self.bert, "8.00")
        Event.objects.filter(pk=deleted.pk).update(status=Event.Status.DELETED)
        Event.objects.filter(pk=archived.pk).update(status=Event.Status.ARCHIVED)

        self.assertEqual(self.names(), ["Bert Bell"])

    def test_hidden_and_deleted_accounts_are_left_out(self):
        event = self.event("One")
        for referee in (self.anna, self.bert, self.cleo):
            self.grade(event, referee, "8.00")
        self.anna.user.account.hidden = True
        self.anna.user.account.save()
        self.bert.user.account.deleted = True
        self.bert.user.account.save()

        self.assertEqual(self.names(), ["Cleo Cole"])


class TestFilters(RankingTestCase):
    def test_only_events_of_any_selected_category_count(self):
        national = CompetitionCategory.objects.get(name="National")
        other = CompetitionCategory.objects.create(name="Other")
        third = CompetitionCategory.objects.create(name="Third")
        # Two of the selected categories: the grade still counts once.
        both = self.event("Both", categories=("National", "Other"))
        self.grade(both, self.anna, "8.00")
        self.grade(self.event("Other", categories=("Other",)), self.anna, "6.00")
        self.grade(self.event("Third", categories=("Third",)), self.anna, "10.00")

        self.assertEqual(
            self.rows(category=[national.pk, other.pk]),
            [(1, "Anna Ames", 2, "7.0")],
        )
        self.assertEqual(self.rows(category=third.pk)[0][2:], (1, "10.0"))
        self.assertEqual(self.rows()[0][2], 3)

    def test_the_period_limits_the_events_by_their_start(self):
        days = {
            self.anna: date(2027, 1, 1),
            self.bert: date(2026, 12, 31),
            self.cleo: date(2026, 6, 15),
            self.dora: date(2025, 12, 31),
        }
        for referee, day in days.items():
            start = timezone.make_aware(datetime.combine(day, datetime.min.time()))
            self.grade(self.event(day.isoformat(), start=start), referee, "8.00")
        anna, bert, cleo, dora = "Anna Ames", "Bert Bell", "Cleo Cole", "Dora Dunn"

        self.assertEqual(self.names(period="current_year"), [anna])
        self.assertEqual(self.names(period="last_year"), [bert, cleo])
        self.assertEqual(self.names(period="current_and_last_year"), [anna, bert, cleo])
        self.assertEqual(self.names(period="rolling_12_months"), [anna, bert])
        self.assertEqual(
            self.names(period="rolling_24_months"), [anna, bert, cleo, dora]
        )
        self.assertEqual(self.names(), [anna, bert])

    def test_a_rolling_period_from_a_leap_day(self):
        self.assertEqual(
            period_days(Period.ROLLING_12_MONTHS, date(2028, 2, 29)),
            (date(2027, 3, 1), date(2028, 2, 29)),
        )

    def test_invalid_criteria_are_refused(self):
        for params in ({"period": "ever"}, {"category": "x"}):
            response = self.client.get(reverse("ranking"), params)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, params)


class TestDetails(RankingTestCase):
    def test_details_give_graded_events_oldest_first_and_grades_by_event(self):
        late = self.event("Late", start=NOW - timedelta(days=5))
        early = self.event("Early", start=NOW - timedelta(days=50))
        self.event("Ungraded")
        self.grade(late, self.anna, "9.00")
        self.grade(early, self.anna, "8.00")
        self.grade(late, self.bert, "7.00")

        data = self.get(details="true")

        self.assertEqual([e["name"] for e in data["events"]], ["Early", "Late"])
        self.assertEqual(
            [r["grades"] for r in data["referees"]],
            [
                {str(early.pk): "8.00", str(late.pk): "9.00"},
                {str(late.pk): "7.00"},
            ],
        )

    def test_the_plain_ranking_holds_no_grades_of_single_events_or_notes(self):
        self.grade(self.event("One"), self.anna, "9.00")

        data = self.get()

        self.assertNotIn("events", data)
        self.assertEqual(
            set(data["referees"][0]),
            {"position", "referee", "name", "events", "average"},
        )

    def test_an_event_has_a_category_if_all_its_days_have_that_one(self):
        CompetitionCategory.objects.create(name="Other")
        national = CompetitionCategory.objects.get(name="National")
        one = self.event("One day", start=NOW - timedelta(days=40))
        two = self.event("Two days", start=NOW - timedelta(days=30))
        mixed = self.event("Mixed days", start=NOW - timedelta(days=20))
        both = self.event(
            "Both", start=NOW - timedelta(days=10), categories=("National", "Other")
        )
        make_competition(two, self.viewer.referee)
        make_competition(mixed, self.viewer.referee, category_names=("Other",))
        for event in (one, two, mixed, both):
            Application.objects.create(
                competition=event.competitions.first(),
                user=self.anna,
                status=Application.Status.PARTICIPATED,
            )
            Grade.objects.create(event=event, referee=self.anna, grade="8.00")

        events = self.get(details="true")["events"]

        expected = {"id": national.pk, "name": "National"}
        self.assertEqual(
            [e["category"] for e in events], [expected, expected, None, None]
        )

    def test_login_is_required(self):
        self.client.force_authenticate(None)

        response = self.client.get(reverse("ranking"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class TestAccess(RankingTestCase):
    def statuses(self, user):
        """The status of the ranking and of the ranking by event for the user."""
        self.client.force_authenticate(user)
        url = reverse("ranking")
        return (
            self.client.get(url).status_code,
            self.client.get(url, {"details": "true"}).status_code,
        )

    def test_the_groups_start_empty(self):
        for name in ("Ranking Viewer", "Detailed Ranking Viewer"):
            group = Group.objects.get(name=name)
            self.assertEqual(group.user_set.exclude(pk=self.viewer.pk).count(), 0)

    def test_each_group_opens_its_views(self):
        plain = self.join(make_user("plain"), "Ranking Viewer")
        detailed = self.join(make_user("detailed"), "Detailed Ranking Viewer")

        self.assertEqual(self.statuses(plain), (200, 403))
        self.assertEqual(self.statuses(detailed), (200, 200))

    def test_category_roles_and_system_administrators_see_nothing(self):
        staff = make_user("staff", is_staff=True)
        national = CompetitionCategory.objects.get(name="National")
        member = make_user("role")
        member.groups.add(national.members, national.admins, national.observers)
        member.groups.add(national.viewers)

        self.assertEqual(self.statuses(staff), (403, 403))
        self.assertEqual(self.statuses(User.objects.get(pk=member.pk)), (403, 403))
        self.assertEqual(self.statuses(make_superuser("boss")), (200, 200))


class TestQueries(RankingTestCase):
    def queries(self):
        # A fresh user, without permissions cached by an earlier request.
        self.client.force_authenticate(User.objects.get(pk=self.viewer.pk))
        with CaptureQueriesContext(connection) as captured:
            self.get(details="true")
        return len(captured)

    def test_the_number_of_queries_does_not_grow(self):
        first = self.event("One")
        self.grade(first, self.anna, "8.00")
        self.attend(first, self.dora)
        before = self.queries()
        for number, referee in enumerate((self.anna, self.bert, self.cleo)):
            self.grade(self.event(f"More {number}"), referee, "7.00")
        for name in ("eve", "finn"):
            self.attend(first, self.referee(name, name.title(), "Fox"))

        self.assertEqual(self.queries(), before)
