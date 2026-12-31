from datetime import timedelta

from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from api.tests.test_event_edit import EventEditTestCase
from api.tests.test_event_edit import member_of
from competition.models import CompetitionCategory
from competition.models import Event
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_location
from ref_sys.tests.factories import make_user
from referee.models import RefereeLicense

Status = Event.Status


class TestStatusModel(APITestCase):
    def test_new_event_is_active(self):
        self.assertEqual(make_event().status, Status.ACTIVE)

    def test_status_is_stored_as_number(self):
        self.assertEqual(
            {s.label: s.value for s in Status},
            {"Deleted": -2, "Archived": -1, "Active": 0, "Hidden": 1, "Preview": 2},
        )

    def test_archive_and_delete_set_the_status(self):
        event = make_event()
        event.archive()
        event.refresh_from_db()
        self.assertEqual(event.status, Status.ARCHIVED)
        event.mark_deleted()
        event.refresh_from_db()
        self.assertEqual(event.status, Status.DELETED)

    def test_counts_may_be_zero_or_empty(self):
        user = make_user("ref")
        for value in (0, None):
            with self.subTest(value=value):
                competition = make_competition(
                    make_event(),
                    user.referee,
                    competition_fields=value,
                    referees=value,
                    observers=value,
                )
                competition.full_clean()

    def test_counts_may_not_be_negative(self):
        competition = make_competition(make_event(), make_user("ref").referee)
        for field in ("competition_fields", "referees", "observers"):
            with self.subTest(field=field):
                setattr(competition, field, -1)
                with self.assertRaises(ValidationError):
                    competition.full_clean()
                setattr(competition, field, None)


class TestOverview(APITestCase):
    def setUp(self):
        self.client.force_authenticate(make_user("john"))
        self.events = {s: make_event(f"{s.label} Event", status=s) for s in Status}

    def names(self, url):
        response = self.client.get(reverse(url))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [e["name"] for e in response.data]

    def test_future_events_show_only_active(self):
        self.assertEqual(self.names("event-list-future"), ["Active Event"])

    def test_detail_reachable_by_link_unless_deleted(self):
        for event_status, event in self.events.items():
            with self.subTest(status=event_status.label):
                response = self.client.get(reverse("event-detail", args=[event.pk]))
                expected = (
                    status.HTTP_404_NOT_FOUND
                    if event_status == Status.DELETED
                    else status.HTTP_200_OK
                )
                self.assertEqual(response.status_code, expected)
                if expected == status.HTTP_200_OK:
                    self.assertEqual(response.data["status"], event_status)

    def test_past_events_leave_out_deleted(self):
        for event in self.events.values():
            event.start = timezone.now() - timedelta(days=3)
            event.save()
        response = self.client.get(reverse("event-list-past"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = {e["name"] for e in response.data["results"]}
        self.assertNotIn("Deleted Event", names)
        self.assertIn("Archived Event", names)


class TestCreateWithStatus(APITestCase):
    def setUp(self):
        user = make_user("john")
        user.groups.add(Group.objects.get(name="National Admin"))
        self.client.force_authenticate(user)
        self.referee = user.referee
        self.location = make_location()

    def post(self, **kwargs):
        start = timezone.now() + timedelta(days=30)
        data = {
            "name": "Swiss Open",
            "location": self.location.pk,
            "competitions": [
                {
                    "invitor": self.referee.pk,
                    "desired_level": RefereeLicense.objects.get(name="National B").pk,
                    "start": start.isoformat(),
                    "duration": "08:00:00",
                    "category": [CompetitionCategory.objects.get(name="National").pk],
                    "competition_fields": 0,
                    "referees": 0,
                    "observers": 0,
                }
            ],
            **kwargs,
        }
        return self.client.post(reverse("event-create"), data, format="json")

    def test_defaults_to_active(self):
        response = self.post()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["status"], Status.ACTIVE)
        self.assertEqual(Event.objects.get().status, Status.ACTIVE)

    def test_counts_may_be_zero(self):
        response = self.post()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        competition = Event.objects.get().competitions.get()
        self.assertEqual(
            (
                competition.competition_fields,
                competition.referees,
                competition.observers,
            ),
            (0, 0, 0),
        )

    def test_creator_may_choose_hidden_or_preview(self):
        for choice in (Status.HIDDEN, Status.PREVIEW):
            with self.subTest(status=choice.label):
                response = self.post(name=choice.label, status=choice)
                self.assertEqual(
                    response.status_code, status.HTTP_201_CREATED, response.data
                )
                self.assertEqual(
                    Event.objects.get(name=choice.label).status, choice.value
                )

    def test_cannot_create_archived_or_deleted(self):
        for choice in (Status.ARCHIVED, Status.DELETED):
            with self.subTest(status=choice.label):
                response = self.post(status=choice)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("status", response.data)
        self.assertFalse(Event.objects.exists())


class TestEditStatus(EventEditTestCase):
    def test_edit_form_loads_status(self):
        self.assertEqual(self.load()["status"], Status.ACTIVE)

    def test_may_change_to_preview(self):
        data = {**self.form_data(), "status": Status.PREVIEW}
        response = self.save(data)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Status.PREVIEW)

    def test_cannot_set_archived_through_the_form(self):
        data = {**self.form_data(), "status": Status.ARCHIVED}
        response = self.save(data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_archived_event_is_read_only(self):
        data = self.form_data()
        self.event.archive()
        response = self.save(data)
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Status.ARCHIVED)

    def test_delete_sets_status(self):
        response = self.client.delete(self.url())
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Status.DELETED)
        self.assertEqual(self.event.competitions.count(), 2)
        self.assertEqual(self.client.get(self.url()).status_code, 404)

    def set_status(self, value, event=None):
        url = reverse("event-status", args=[(event or self.event).pk])
        return self.client.patch(url, {"status": value}, format="json")

    def test_archive_and_reactivate(self):
        response = self.set_status(Status.ARCHIVED)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Status.ARCHIVED)
        response = self.set_status(Status.ACTIVE)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Status.ACTIVE)

    def test_restore_a_deleted_event(self):
        self.event.mark_deleted()
        response = self.set_status(Status.ACTIVE)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Status.ACTIVE)

    def test_status_must_be_known(self):
        response = self.set_status(7)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_others_may_not_delete_or_archive(self):
        other = member_of("other", "Region 2 Admin")
        self.client.force_authenticate(other)
        self.assertEqual(
            self.client.delete(self.url()).status_code, status.HTTP_403_FORBIDDEN
        )
        self.assertEqual(
            self.set_status(Status.ARCHIVED).status_code, status.HTTP_403_FORBIDDEN
        )
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Status.ACTIVE)
