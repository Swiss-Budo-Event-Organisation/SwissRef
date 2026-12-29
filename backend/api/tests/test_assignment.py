from datetime import timedelta

from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from api.tests.test_invitation import InvitationTestCase
from competition.models import Application
from competition.models import Invitation
from competition.models import InvitedReferee
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user

Status = Application.Status


class AssignmentTestCase(InvitationTestCase):
    """The grid: one event, two competitions, the second three hours later."""

    def setUp(self):
        super().setUp()
        # Midday of the local day, so that the second competition starts on
        # the same day whatever the time the tests run at.
        self.competition.start = timezone.localtime(self.competition.start).replace(
            hour=12, minute=0, second=0, microsecond=0
        )
        self.competition.save()
        self.second = make_competition(
            self.event,
            self.invitor.referee,
            start=self.competition.start + timedelta(hours=3),
        )
        self.assignment_url = reverse("competition-assignment")

    def overview(self, *competitions, referees=()):
        ids = ",".join(str(c.pk) for c in competitions)
        url = f"{self.assignment_url}?competitions={ids}"
        if referees:
            url += "&referees=" + ",".join(str(r.pk) for r in referees)
        return self.client.get(url)

    def pick(self, picks):
        return self.client.put(
            self.assignment_url,
            {
                "competitions": {
                    str(c.pk): [r.pk for r in rs] for c, rs in picks.items()
                }
            },
            format="json",
        )

    def status_in(self, referee, competition):
        return Application.objects.get(user=referee, competition=competition).status


class TestQueryCounts(AssignmentTestCase):
    """The grid and the options take as many queries for 7 events as for 1."""

    def add_event(self, index):
        start = self.competition.start + timedelta(minutes=30 * (index + 1))
        event = make_event(f"Event {index}", start=start)
        competition = make_competition(event, self.invitor.referee, start=start)
        for referee in (self.anna, self.ben):
            Application.objects.create(user=referee, competition=competition)
        return competition

    def grid_queries(self, competitions):
        with CaptureQueriesContext(connection) as queries:
            response = self.overview(*competitions, referees=[self.anna])
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return len(queries), response

    def test_the_grid_takes_a_constant_number_of_queries(self):
        added = [self.add_event(0)]
        self.send(self.anna, head_referee=self.anna)
        self.pick({added[0]: [self.anna], self.second: [self.ben]})
        base, _ = self.grid_queries([self.competition, self.second, *added])
        added += [self.add_event(index) for index in range(1, 7)]
        self.pick({c: [self.anna] for c in added})

        more, response = self.grid_queries([self.competition, self.second, *added][:10])

        self.assertEqual(len(response.data["competitions"]), 9)
        self.assertEqual(more, base)
        self.assertLessEqual(more, 18)

    def test_saving_an_unchanged_grid_takes_a_constant_number_of_queries(self):
        def save_queries(competitions):
            picks = {c: [self.anna] for c in competitions}
            self.pick(picks)
            with CaptureQueriesContext(connection) as queries:
                response = self.pick(picks)
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            return len(queries)

        added = [self.add_event(0)]
        base = save_queries(added)
        added += [self.add_event(index) for index in range(1, 7)]

        self.assertEqual(save_queries(added), base)

    def test_the_options_take_a_constant_number_of_queries(self):
        url = reverse("competition-assignment-options")

        def count():
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(url)
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            return len(queries)

        count()  # The user's permissions are loaded once and then cached.
        base = count()
        for index in range(6):
            Group.objects.create(name=f"Group {index}").user_set.add(self.anna.user)

        self.assertEqual(count(), base)
        self.assertLessEqual(base, 6)


class TestRowDetails(AssignmentTestCase):
    def test_rows_have_the_licence_and_place_of_their_referee_only(self):
        from helper.models import Address
        from referee.models import Examination
        from referee.models import RefereeLicense

        regional = RefereeLicense.objects.get(name="Regional")
        for referee in (self.anna, self.dan):
            Examination.objects.create(
                candidate=referee, license=regional, date="2030-01-01"
            )
        self.anna.address = Address.objects.create(
            street="Main Street", area_code="3011", city="Bern"
        )
        self.anna.save()
        Application.objects.create(user=self.anna, competition=self.second)

        rows = {
            r["referee"]: r for r in self.overview(self.competition).data["referees"]
        }

        self.assertEqual(rows[self.anna.pk]["license"]["name"], "Regional")
        self.assertEqual(rows[self.anna.pk]["place"], "3011 Bern")
        # Dan is no row until she is added, and then her licence is there.
        self.assertNotIn(self.dan.pk, rows)
        added = self.overview(self.competition, referees=[self.dan]).data["referees"]
        cleo = next(r for r in added if r["referee"] == self.dan.pk)
        self.assertEqual(cleo["license"]["name"], "Regional")
        self.assertIsNone(cleo["place"])


class TestAssignmentOverview(AssignmentTestCase):
    def test_lists_a_row_per_referee_with_their_applications(self):
        Application.objects.create(user=self.anna, competition=self.second)
        response = self.overview(self.competition, self.second)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        rows = {r["referee"]: r for r in response.data["referees"]}
        self.assertEqual(
            [r["name"] for r in response.data["referees"]],
            ["Anna Arm", "Ben Bein", "Cleo Clinch"],
        )
        self.assertEqual(
            set(rows[self.anna.pk]["applications"]),
            {str(self.competition.pk), str(self.second.pk)},
        )
        self.assertEqual(
            set(rows[self.ben.pk]["applications"]), {str(self.competition.pk)}
        )
        self.assertEqual(rows[self.anna.pk]["picked"], [])

    def test_competitions_come_in_order_with_their_numbers(self):
        self.competition.referees = 3
        self.competition.save()
        response = self.overview(self.second, self.competition)

        first, second = response.data["competitions"]
        self.assertEqual(
            (first["id"], second["id"]), (self.competition.pk, self.second.pk)
        )
        self.assertEqual(first["needed"], 3)
        self.assertEqual(first["applied"], 3)
        self.assertEqual(first["picked"], 0)
        self.assertIsNone(first["sent"])

    def test_cancelled_applications_get_no_row(self):
        Application.objects.filter(user=self.cleo).update(status=Status.CANCELLED)
        response = self.overview(self.competition)

        names = [r["name"] for r in response.data["referees"]]
        self.assertEqual(names, ["Anna Arm", "Ben Bein"])

    def test_selected_referees_without_an_application_are_listed(self):
        dan = self.dan
        Application.objects.create(
            user=dan, competition=self.second, status=Status.SELECTED
        )
        response = self.overview(self.competition, self.second)

        row = next(r for r in response.data["referees"] if r["referee"] == dan.pk)
        self.assertEqual(row["picked"], [self.second.pk])
        self.assertNotIn(str(self.competition.pk), row["applications"])

    def test_added_referees_get_a_row(self):
        response = self.overview(self.competition, referees=[self.dan])

        self.assertIn(self.dan.pk, [r["referee"] for r in response.data["referees"]])

    def test_sent_invitations_are_marked(self):
        self.send(self.anna, head_referee=self.ben)
        response = self.overview(self.competition, self.second)

        rows = {r["referee"]: r for r in response.data["referees"]}
        self.assertEqual(rows[self.anna.pk]["invited"], [self.competition.pk])
        self.assertEqual(rows[self.anna.pk]["picked"], [self.competition.pk])
        self.assertEqual(rows[self.cleo.pk]["invited"], [])
        sent = response.data["competitions"][0]["sent"]
        self.assertIsNotNone(sent)

    def test_appointments_outside_the_grid_are_listed(self):
        other = make_competition(
            make_event("Zurich Cup", start=self.competition.start),
            self.invitor.referee,
            start=self.competition.start + timedelta(hours=1),
        )
        Application.objects.create(
            user=self.ben, competition=other, status=Status.INVITED
        )
        response = self.overview(self.competition)

        rows = {r["referee"]: r for r in response.data["referees"]}
        [appointment] = rows[self.ben.pk]["outside_appointments"]
        self.assertEqual(appointment["competition"], other.pk)
        self.assertEqual(appointment["event_name"], "Zurich Cup")
        self.assertEqual(rows[self.anna.pk]["outside_appointments"], [])

    def test_appointments_inside_the_grid_are_not_outside_ones(self):
        Application.objects.create(
            user=self.ben, competition=self.second, status=Status.SELECTED
        )
        response = self.overview(self.competition, self.second)

        rows = {r["referee"]: r for r in response.data["referees"]}
        self.assertEqual(rows[self.ben.pk]["outside_appointments"], [])


class TestAssignmentAccess(AssignmentTestCase):
    def test_other_users_may_not_see_or_pick(self):
        self.client.force_authenticate(make_user("stranger"))

        self.assertEqual(
            self.overview(self.competition).status_code, status.HTTP_403_FORBIDDEN
        )
        response = self.pick({self.competition: [self.anna]})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.status_in(self.anna, self.competition), Status.APPLIED)

    def test_every_competition_needs_its_invitor(self):
        other = make_competition(self.event, make_user("other").referee)
        response = self.overview(self.competition, other)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_may_assign_any_competition(self):
        self.client.force_authenticate(make_superuser("boss"))

        self.assertEqual(
            self.overview(self.competition, self.second).status_code,
            status.HTTP_200_OK,
        )

    def test_unknown_competitions_are_not_found(self):
        response = self.client.get(f"{self.assignment_url}?competitions=99999")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_competitions_are_required(self):
        response = self.client.get(self.assignment_url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_anonymous_users_are_refused(self):
        self.client.force_authenticate(None)

        response = self.overview(self.competition)
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestSaveAssignment(AssignmentTestCase):
    def test_picked_referees_become_selected(self):
        response = self.pick(
            {self.competition: [self.anna, self.ben], self.second: [self.cleo]}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.status_in(self.anna, self.competition), Status.SELECTED)
        self.assertEqual(self.status_in(self.ben, self.competition), Status.SELECTED)
        self.assertEqual(self.status_in(self.cleo, self.competition), Status.APPLIED)
        # Cleo applied for the first competition only: she gets a second
        # application, selected.
        self.assertEqual(self.status_in(self.cleo, self.second), Status.SELECTED)
        rows = {r["referee"]: r for r in response.data["referees"]}
        self.assertEqual(rows[self.cleo.pk]["picked"], [self.second.pk])

    def test_nothing_is_sent_and_no_draft_is_made(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.pick({self.competition: [self.anna]})

        self.assertFalse(Invitation.objects.exists())
        from django.core import mail

        self.assertEqual(mail.outbox, [])

    def test_unpicking_goes_back_to_applied(self):
        self.pick({self.competition: [self.anna, self.ben]})
        self.pick({self.competition: [self.anna]})

        self.assertEqual(self.status_in(self.anna, self.competition), Status.SELECTED)
        self.assertEqual(self.status_in(self.ben, self.competition), Status.APPLIED)

    def test_unpicking_a_referee_without_application_keeps_the_application(self):
        self.pick({self.second: [self.dan]})
        self.pick({self.second: []})

        self.assertEqual(self.status_in(self.dan, self.second), Status.APPLIED)

    def test_the_invitation_page_starts_with_the_picks(self):
        self.pick({self.competition: [self.anna, self.ben]})
        url = reverse("competition-invitation", args=[self.competition.pk])
        response = self.client.get(url)

        self.assertEqual(
            sorted(r["referee"] for r in response.data["invitation"]["referees"]),
            sorted([self.anna.pk, self.ben.pk]),
        )

    def test_double_assignment_is_allowed(self):
        response = self.pick({self.competition: [self.anna], self.second: [self.anna]})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        rows = {r["referee"]: r for r in response.data["referees"]}
        self.assertEqual(
            rows[self.anna.pk]["picked"], [self.competition.pk, self.second.pk]
        )

    def test_an_unchanged_pick_changes_nothing(self):
        self.pick({self.competition: [self.anna]})
        before = Application.objects.get(user=self.anna).modified
        self.pick({self.competition: [self.anna]})

        self.assertEqual(Application.objects.get(user=self.anna).modified, before)

    def test_unknown_referees_are_refused(self):
        response = self.client.put(
            self.assignment_url,
            {"competitions": {str(self.competition.pk): [99999]}},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancelled_applications_cannot_be_picked(self):
        Application.objects.filter(user=self.anna).update(status=Status.CANCELLED)
        response = self.pick({self.competition: [self.anna]})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.status_in(self.anna, self.competition), Status.CANCELLED)

    def test_staff_may_pick_cancelled_applications(self):
        Application.objects.filter(user=self.anna).update(status=Status.CANCELLED)
        self.client.force_authenticate(make_superuser("boss"))
        response = self.pick({self.competition: [self.anna]})

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.status_in(self.anna, self.competition), Status.SELECTED)

    def test_the_picks_have_to_be_valid(self):
        for body in ({}, {"competitions": {}}, {"competitions": {"x": [1]}}):
            response = self.client.put(self.assignment_url, body, format="json")
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, body)

    def test_a_failure_saves_nothing(self):
        response = self.pick({self.competition: [self.anna], self.second: [self.dan]})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        Application.objects.filter(user=self.ben).update(status=Status.CANCELLED)
        response = self.client.put(
            self.assignment_url,
            {
                "competitions": {
                    str(self.competition.pk): [self.anna.pk, self.cleo.pk],
                    str(self.second.pk): [self.dan.pk, 99999],
                }
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.status_in(self.cleo, self.competition), Status.APPLIED)

    def test_archived_events_are_read_only(self):
        from competition.models import Event

        self.event.status = Event.Status.ARCHIVED
        self.event.save()
        response = self.pick({self.competition: [self.anna]})

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(self.status_in(self.anna, self.competition), Status.APPLIED)


class TestAssignmentWithInvitations(AssignmentTestCase):
    """Competitions that already have a draft or a sent invitation."""

    def test_a_draft_follows_the_picks_and_keeps_roles(self):
        self.save(self.anna, self.ben, head_referee=self.anna)
        self.pick({self.competition: [self.anna, self.cleo]})

        [draft] = Invitation.objects.all()
        roles = {
            row.application.user_id: row.role
            for row in draft.invited_referees.select_related("application")
        }
        self.assertEqual(
            roles,
            {
                self.anna.pk: InvitedReferee.Role.HEAD_REFEREE,
                self.cleo.pk: InvitedReferee.Role.REFEREE,
            },
        )
        self.assertEqual(draft.subject, "Invitation Swiss Open")
        self.assertEqual(draft.message, "See you on the mat.")
        self.assertEqual(self.status_in(self.cleo, self.competition), Status.SELECTED)
        # Ben applied only: he is not "not selected" just because he was
        # taken out of the grid.
        self.assertEqual(self.status_in(self.ben, self.competition), Status.APPLIED)

    def test_each_application_is_logged_once_with_its_final_status(self):
        from audit.models import LogEntry

        self.save(self.anna, self.ben, head_referee=self.anna)
        before = (
            LogEntry.objects.order_by("-id").values_list("id", flat=True).first() or 0
        )
        self.pick({self.competition: [self.anna, self.cleo]})

        entries = LogEntry.objects.filter(
            target_type__model="application", id__gt=before
        )
        changes = [
            (e.target_id, c["old"], c["new"])
            for e in entries
            for c in e.changes
            if c["field"] == "status"
        ]
        ids = [change[0] for change in changes]
        self.assertEqual(len(ids), len(set(ids)))
        ben = Application.objects.get(user=self.ben, competition=self.competition)
        self.assertIn((str(ben.pk), Status.SELECTED, Status.APPLIED), changes)

    def test_a_draft_keeps_the_travel_groups_of_those_who_stay(self):
        self.save(
            self.anna,
            self.ben,
            head_referee=self.anna,
            travel={self.anna: 1, self.ben: 1},
            travel_groups=1,
        )
        self.pick({self.competition: [self.anna, self.cleo]})

        [draft] = Invitation.objects.all()
        self.assertEqual(draft.travel_groups, 1)
        groups = {
            row.application.user_id: row.travel_group
            for row in draft.invited_referees.select_related("application")
        }
        self.assertEqual(groups, {self.anna.pk: 1, self.cleo.pk: None})

    def test_a_change_after_sending_makes_a_draft(self):
        self.send(self.anna, self.ben, head_referee=self.anna)
        sent = Invitation.objects.get()
        self.pick({self.competition: [self.anna, self.cleo]})

        draft = Invitation.objects.exclude(pk=sent.pk).get()
        self.assertIsNone(draft.sent)
        self.assertEqual(draft.previous_invitation, sent)
        # Ben stays invited until the changed invitation is sent.
        self.assertEqual(self.status_in(self.ben, self.competition), Status.INVITED)
        self.assertEqual(self.status_in(self.cleo, self.competition), Status.SELECTED)
        response = self.overview(self.competition)
        rows = {r["referee"]: r for r in response.data["referees"]}
        self.assertEqual(rows[self.ben.pk]["picked"], [])
        self.assertEqual(rows[self.ben.pk]["invited"], [self.competition.pk])
        self.assertTrue(response.data["competitions"][0]["has_draft"])

    def test_the_same_picks_after_sending_make_no_draft(self):
        self.send(self.anna, head_referee=self.anna)
        self.pick({self.competition: [self.anna]})

        self.assertEqual(Invitation.objects.count(), 1)


class TestGridSize(AssignmentTestCase):
    def competitions(self, count):
        return [
            make_competition(
                self.event,
                self.invitor.referee,
                start=self.competition.start + timedelta(minutes=index),
            )
            for index in range(count)
        ]

    def test_the_grid_shows_at_most_10_competitions(self):
        self.assertEqual(self.overview(*self.competitions(10)).status_code, 200)
        response = self.overview(*self.competitions(11))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("competitions", response.data)

    def test_saving_takes_at_most_10_competitions(self):
        self.assertEqual(
            self.pick({c: [] for c in self.competitions(11)}).status_code,
            status.HTTP_400_BAD_REQUEST,
        )


class TestAssignmentCompetitions(AssignmentTestCase):
    def setUp(self):
        super().setUp()
        self.assignment_url = reverse("competition-assignment-competitions")

    def day(self, competition):
        return timezone.localtime(competition.start).date().isoformat()

    def test_lists_the_competitions_of_a_day(self):
        later = make_competition(
            make_event("Later", start=self.competition.start + timedelta(days=3)),
            self.invitor.referee,
        )
        response = self.client.get(
            self.assignment_url, {"date": self.day(self.competition)}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [c["id"] for c in response.data]
        self.assertEqual(ids, [self.competition.pk, self.second.pk])
        self.assertNotIn(later.pk, ids)
        self.assertEqual(response.data[0]["event_name"], "Swiss Open")
        # Only the details and when the invitation went out: the counts of the
        # grid wait until the competitions are chosen.
        self.assertIsNone(response.data[0]["sent"])
        for key in ("applied", "picked", "has_draft"):
            self.assertNotIn(key, response.data[0])

    def test_shows_when_the_invitation_went_out(self):
        self.send(self.anna, head_referee=self.anna)
        response = self.client.get(
            self.assignment_url, {"date": self.day(self.competition)}
        )

        sent = {c["id"]: c["sent"] for c in response.data}
        self.assertIsNotNone(sent[self.competition.pk])
        self.assertIsNone(sent[self.second.pk])

    def test_the_number_of_queries_does_not_grow_with_the_competitions(self):
        day = self.day(self.competition)

        def count():
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(self.assignment_url, {"date": day})
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            return len(queries), len(response.data)

        # With an invitation already, so that the counts of its referees run.
        self.send(self.anna, head_referee=self.anna)
        base, listed = count()
        for index in range(5):
            extra = make_competition(
                self.event,
                self.invitor.referee,
                start=self.competition.start + timedelta(minutes=10 + index),
            )
            Application.objects.create(user=self.anna, competition=extra)
            Invitation.objects.create(competition=extra, sent=timezone.now())
        more, listed_more = count()

        self.assertEqual(listed_more, listed + 5)
        self.assertEqual(more, base)
        self.assertLessEqual(more, 12)

    def test_without_dates_the_next_30_days_are_listed(self):
        def make(days):
            start = timezone.now() + timedelta(days=days)
            return make_competition(
                make_event(f"In {days}", start=start), self.invitor.referee, start=start
            )

        soon, far = make(10), make(45)
        ids = [c["id"] for c in self.client.get(self.assignment_url).data]

        self.assertIn(soon.pk, ids)
        self.assertNotIn(far.pk, ids)

    def test_start_and_end_narrow_the_days(self):
        def make(days):
            start = timezone.now() + timedelta(days=days)
            return make_competition(
                make_event(f"In {days}", start=start), self.invitor.referee, start=start
            )

        soon, far = make(10), make(45)

        def listed(**params):
            response = self.client.get(self.assignment_url, params)
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            return [c["id"] for c in response.data]

        day = lambda c: self.day(c)  # noqa: E731
        self.assertEqual(listed(start=day(far), end=day(far)), [far.pk])
        # Without an end, 30 days from the start are listed.
        self.assertIn(soon.pk, listed(start=day(soon)))
        self.assertNotIn(far.pk, listed(start=day(soon)))
        self.assertIn(far.pk, listed(start=day(soon), end=day(far)))
        self.assertNotIn(soon.pk, listed(start=day(far)))

    def test_an_end_before_the_start_is_refused(self):
        response = self.client.get(
            self.assignment_url, {"start": "2030-01-02", "end": "2030-01-01"}
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("end", response.data)

    def test_a_malformed_start_is_refused(self):
        response = self.client.get(self.assignment_url, {"start": "soon"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("start", response.data)

    def test_only_the_users_own_competitions(self):
        other = make_competition(
            self.event, make_user("other").referee, start=self.competition.start
        )
        response = self.client.get(
            self.assignment_url, {"date": self.day(self.competition)}
        )

        self.assertNotIn(other.pk, [c["id"] for c in response.data])
        self.client.force_authenticate(make_superuser("boss"))
        response = self.client.get(
            self.assignment_url, {"date": self.day(self.competition)}
        )
        self.assertIn(other.pk, [c["id"] for c in response.data])

    def test_archived_and_deleted_events_are_left_out(self):
        from competition.models import Event

        for event_status in (Event.Status.ARCHIVED, Event.Status.DELETED):
            self.event.status = event_status
            self.event.save()
            response = self.client.get(
                self.assignment_url, {"date": self.day(self.competition)}
            )
            self.assertEqual(response.data, [])

    def test_without_a_date_it_lists_what_is_coming(self):
        response = self.client.get(self.assignment_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data, list)

    def test_a_malformed_date_is_refused(self):
        response = self.client.get(self.assignment_url, {"date": "tomorrow"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class TestAssignmentOptions(AssignmentTestCase):
    def setUp(self):
        super().setUp()
        self.options_url = reverse("competition-assignment-options")

    def test_invitors_of_a_coming_competition_may_assign(self):
        response = self.client.get(self.options_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["can_assign"])

    def test_others_may_not(self):
        self.client.force_authenticate(make_user("stranger"))
        response = self.client.get(self.options_url)

        self.assertFalse(response.data["can_assign"])
        self.assertEqual(response.data["groups"], [])

    def test_invitors_of_past_competitions_only_may_not(self):
        self.event.start = self.event.start - timedelta(days=400)
        self.event.save()
        for competition in (self.competition, self.second):
            competition.start = competition.start - timedelta(days=400)
            competition.save()

        self.assertFalse(self.client.get(self.options_url).data["can_assign"])

    def test_staff_may_assign(self):
        self.client.force_authenticate(make_superuser("boss"))

        self.assertTrue(self.client.get(self.options_url).data["can_assign"])

    def test_groups_come_with_their_number_of_referees(self):
        response = self.client.get(self.options_url)

        observers = next(
            g for g in response.data["groups"] if g["name"] == self.observers.name
        )
        self.assertEqual(observers["count"], 3)

    def test_referees_of_a_group_can_be_added(self):
        response = self.client.get(
            f"{self.assignment_url}?competitions={self.competition.pk}"
            f"&groups={self.observers.pk}"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["referees"]), 3)
        # Dan is in no group and didn't apply: no row.
        self.assertNotIn(self.dan.pk, [r["referee"] for r in response.data["referees"]])

    def test_group_members_without_an_application_get_a_row(self):
        erik = make_user("erik").referee
        erik.user.groups.add(self.observers)
        response = self.client.get(
            f"{self.assignment_url}?competitions={self.competition.pk}"
            f"&groups={self.observers.pk}"
        )

        self.assertIn(erik.pk, [r["referee"] for r in response.data["referees"]])
