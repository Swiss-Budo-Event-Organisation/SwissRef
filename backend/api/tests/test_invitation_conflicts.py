from datetime import timedelta

from django.urls import reverse
from rest_framework import status

from api.tests.test_invitation import InvitationTestCase
from competition.models import Application
from competition.models import Event
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event

Status = Application.Status


class TestInvitationConflicts(InvitationTestCase):
    """
    Referees with an overlapping appointment: the invitor is told on saving
    or sending and may go ahead once they acknowledged the conflicts.
    """

    def setUp(self):
        super().setUp()
        # The competition runs from the event's start for 8 hours.
        self.other_event = make_event("Zurich Cup", start=self.competition.start)
        self.other = make_competition(
            self.other_event,
            self.invitor.referee,
            start=self.competition.start + timedelta(hours=4),
        )

    def appointment(self, referee, application_status, competition=None):
        return Application.objects.create(
            user=referee,
            competition=competition or self.other,
            status=application_status,
        )

    def test_saving_lists_the_conflicting_referees(self):
        self.appointment(self.ben, Status.INVITED)
        self.appointment(self.anna, Status.SELECTED)
        response = self.save(self.anna, self.ben, self.cleo)

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["code"], "invitation_conflicts")
        conflicts = response.data["conflicts"]
        self.assertEqual([c["name"] for c in conflicts], ["Anna Arm", "Ben Bein"])
        self.assertEqual(conflicts[1]["referee"], self.ben.pk)
        [appointment] = conflicts[1]["appointments"]
        self.assertEqual(appointment["competition"], self.other.pk)
        self.assertEqual(appointment["event_name"], "Zurich Cup")
        self.assertEqual(appointment["status"], Status.INVITED)
        # Nothing was saved.
        self.assertFalse(self.competition.invitations.exists())
        self.assertEqual(self.status_of(self.anna), Status.APPLIED)

    def test_saving_with_acknowledged_conflicts(self):
        self.appointment(self.ben, Status.INVITED)
        response = self.save(self.anna, self.ben, acknowledge_conflicts=True)

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.status_of(self.ben), Status.SELECTED)

    def test_sending_is_checked(self):
        self.appointment(self.ben, Status.INVITED)
        response = self.send(self.anna, self.ben, head_referee=self.anna)

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertIsNone(
            self.competition.invitations.filter(sent__isnull=False).first()
        )

        response = self.send(
            self.anna, self.ben, head_referee=self.anna, acknowledge_conflicts=True
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.status_of(self.ben), Status.INVITED)

    def test_marking_as_sent_is_checked(self):
        self.appointment(self.ben, Status.INVITED)
        url = reverse("competition-invitation-mark-sent", args=[self.competition.pk])
        data = self.data([self.ben], head_referee=self.anna)

        response = self.client.post(url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

        response = self.client.post(
            url, {**data, "acknowledge_conflicts": True}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_the_email_preview_is_not_checked(self):
        self.appointment(self.ben, Status.INVITED)
        url = reverse("competition-invitation-email", args=[self.competition.pk])
        response = self.client.post(url, self.data([self.ben]), format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_other_errors_come_first(self):
        self.appointment(self.ben, Status.INVITED)
        response = self.send(self.ben)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("head_referee", response.data)

    def test_participated_counts(self):
        self.appointment(self.ben, Status.PARTICIPATED)
        self.assertEqual(self.save(self.ben).status_code, status.HTTP_409_CONFLICT)

    def test_other_statuses_are_no_appointment(self):
        for application_status in (
            Status.APPLIED,
            Status.NOTSELECTED,
            Status.DECLINED,
            Status.CANCELLED,
            Status.NOSHOW,
        ):
            with self.subTest(status=application_status):
                Application.objects.filter(competition=self.other).delete()
                self.appointment(self.ben, application_status)
                response = self.save(self.ben)
                self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_only_overlapping_times(self):
        end = self.competition.start + self.competition.duration
        before = make_competition(
            self.other_event,
            self.invitor.referee,
            start=self.competition.start - timedelta(hours=8),
        )
        after = make_competition(self.other_event, self.invitor.referee, start=end)
        self.appointment(self.ben, Status.INVITED, before)
        self.appointment(self.anna, Status.INVITED, after)
        # Ending as this one starts, or starting as it ends, is fine.
        self.assertEqual(self.save(self.anna, self.ben).status_code, status.HTTP_200_OK)

        within = make_competition(
            self.other_event,
            self.invitor.referee,
            start=self.competition.start + timedelta(hours=1),
            duration=timedelta(hours=1),
        )
        self.appointment(self.cleo, Status.SELECTED, within)
        response = self.save(self.anna, self.ben, self.cleo)
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(
            [c["referee"] for c in response.data["conflicts"]], [self.cleo.pk]
        )

    def test_another_competition_of_the_same_event_counts(self):
        same_day = make_competition(self.event, self.invitor.referee)
        self.appointment(self.ben, Status.SELECTED, same_day)
        self.assertEqual(self.save(self.ben).status_code, status.HTTP_409_CONFLICT)

    def test_deleted_events_are_left_out(self):
        self.appointment(self.ben, Status.INVITED)
        Event.objects.filter(pk=self.other_event.pk).update(status=Event.Status.DELETED)
        self.assertEqual(self.save(self.ben).status_code, status.HTTP_200_OK)

    def test_lists_every_overlapping_appointment(self):
        third = make_competition(
            self.other_event,
            self.invitor.referee,
            start=self.competition.start + timedelta(hours=2),
        )
        self.appointment(self.ben, Status.INVITED)
        self.appointment(self.ben, Status.SELECTED, third)
        response = self.save(self.ben)
        [conflict] = response.data["conflicts"]
        self.assertEqual(
            [a["competition"] for a in conflict["appointments"]],
            [third.pk, self.other.pk],
        )

    def test_lists_the_conflicts_without_saving(self):
        self.appointment(self.ben, Status.INVITED)
        url = reverse("competition-invitation-conflicts", args=[self.competition.pk])

        response = self.client.post(
            url, self.data([self.anna, self.ben]), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            [c["referee"] for c in response.data["conflicts"]], [self.ben.pk]
        )
        self.assertFalse(self.competition.invitations.exists())
        self.assertEqual(self.status_of(self.anna), Status.APPLIED)

        response = self.client.post(url, self.data([self.anna]), format="json")
        self.assertEqual(response.data["conflicts"], [])

    def test_only_the_invitor_may_list_the_conflicts(self):
        self.client.force_authenticate(self.anna.user)
        url = reverse("competition-invitation-conflicts", args=[self.competition.pk])
        response = self.client.post(url, self.data([self.ben]), format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
