import csv
import io
from datetime import datetime
from datetime import time
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from competition.invitations import cancel_application
from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Accommodation
from competition.models import AccommodationRequest
from competition.models import Application
from competition.tasks import send_accommodation_mails
from helper.models import Address
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user
from ref_sys.tests.factories import member_of


def at(day, hour):
    """The local time on the day."""
    return timezone.make_aware(datetime.combine(day, time(hour)))


class AccommodationTestCase(APITestCase):
    def setUp(self):
        self.admin = member_of("admin", "Region 1 Admin", email="admin@example.com")
        self.anna = member_of(
            "anna", "Region 1", email="anna@example.com", last_name="Aebi"
        )
        self.ben = member_of("ben", "Region 1", email="ben@example.com")
        self.event = make_event("Swiss Open")
        self.day1 = make_competition(
            self.event, self.admin.referee, ["Region 1"], minimum_level=None
        )
        self.day2 = make_competition(
            self.event,
            self.admin.referee,
            ["Region 1"],
            minimum_level=None,
            start=self.day1.start + timedelta(days=1),
        )
        self.hotel = self.offer("Hotel")
        self.first_day = timezone.localdate(self.day1.start)

    def offer(self, name, event=None, **kwargs):
        return Accommodation.objects.create(
            event=event or self.event,
            name=name,
            address=Address.objects.create(street=f"{name} Street", city="Bern"),
            **kwargs,
        )

    def apply(self, user, competition, request=None):
        self.client.force_authenticate(user)
        data = {"user": user.referee.pk, "competition": competition.pk}
        if request is not None:
            data["accommodation_request"] = request
        return self.client.post(reverse("application-create-list"), data, format="json")

    def hotel_request(self, **kwargs):
        return {
            "accommodation": self.hotel.pk,
            "arrival": str(self.first_day - timedelta(days=1)),
            "departure": str(self.first_day + timedelta(days=1)),
            "remark": "Vegetarian",
            **kwargs,
        }


class TestApplyWithRequest(AccommodationTestCase):
    def test_first_application_creates_the_request(self):
        response = self.apply(self.anna, self.day1, self.hotel_request())

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        request = AccommodationRequest.objects.get()
        self.assertEqual(
            (request.event, request.referee, request.accommodation, request.remark),
            (self.event, self.anna.referee, self.hotel, "Vegetarian"),
        )
        self.assertEqual(response.data["accommodation_request"]["id"], request.pk)
        self.assertEqual(Application.objects.get().accommodation_request, request)

    def test_none_needed_is_a_request_too(self):
        response = self.apply(self.anna, self.day1, {"accommodation": None})

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertIsNone(AccommodationRequest.objects.get().accommodation)

    def test_request_needed_when_the_event_offers_accommodation(self):
        response = self.apply(self.anna, self.day1)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("accommodation_request", response.data)
        self.assertFalse(Application.objects.exists())

    def test_no_request_without_offers(self):
        event = make_event("Small Cup")
        day = make_competition(event, self.admin.referee, ["Region 1"])
        day.minimum_level = None
        day.save()

        response = self.apply(self.anna, day)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertIsNone(response.data["accommodation_request"])
        self.assertFalse(AccommodationRequest.objects.exists())

    def test_second_day_uses_the_same_request(self):
        self.apply(self.anna, self.day1, self.hotel_request())

        response = self.apply(self.anna, self.day2)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        request = AccommodationRequest.objects.get()
        self.assertEqual(
            list(request.applications.order_by("pk")),
            list(Application.objects.order_by("pk")),
        )

    def test_offer_of_another_event_is_refused(self):
        other = self.offer("Elsewhere", event=make_event("Other"))

        response = self.apply(
            self.anna, self.day1, self.hotel_request(accommodation=other.pk)
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Application.objects.exists())

    def test_departure_before_arrival_is_refused(self):
        request = self.hotel_request(
            arrival=str(self.first_day), departure=str(self.first_day - timedelta(1))
        )

        response = self.apply(self.anna, self.day1, request)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("departure", response.data["accommodation_request"])

    def test_reactivating_logs_status_and_link_in_one_entry(self):
        from audit.models import LogEntry

        withdrawn = Application.objects.create(
            user=self.anna.referee,
            competition=self.day2,
            status=Application.Status.CANCELLED,
        )
        request = AccommodationRequest.objects.create(
            event=self.event, referee=self.anna.referee
        )
        self.client.force_authenticate(self.admin)

        response = self.client.patch(
            reverse("application-manage", args=[withdrawn.pk]),
            {"status": Application.Status.APPLIED},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        withdrawn.refresh_from_db()
        self.assertEqual(withdrawn.accommodation_request, request)
        entry = LogEntry.objects.filter(
            target_type__model="application", target_id=str(withdrawn.pk)
        ).latest("id")
        self.assertEqual(entry.action, "updated")
        self.assertEqual(
            {c["field"] for c in entry.changes}, {"status", "accommodation_request"}
        )
        self.assertEqual(
            LogEntry.objects.filter(
                target_type__model="application",
                target_id=str(withdrawn.pk),
                batch_id=entry.batch_id,
            ).count(),
            1,
        )

    def test_stay_must_fit_the_offer(self):
        # Check-in from 15:00 the day before, check-out until 11:00.
        self.hotel.start = at(self.first_day - timedelta(days=1), 15)
        self.hotel.end = at(self.first_day + timedelta(days=2), 11)
        self.hotel.save()
        day = timedelta(days=1)
        cases = {
            "arrival": {"arrival": str(self.first_day - 2 * day)},
            "departure": {"departure": str(self.first_day + 3 * day)},
        }
        for field, stay in cases.items():
            with self.subTest(field=field):
                response = self.apply(self.anna, self.day1, self.hotel_request(**stay))

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(
                    response.data["accommodation_request"][field],
                    ["The accommodation is not available on that day."],
                )
        self.assertFalse(Application.objects.exists())

        # The first and the last day are fine.
        stay = {
            "arrival": str(self.first_day - timedelta(days=1)),
            "departure": str(self.first_day + timedelta(days=2)),
        }
        response = self.apply(self.anna, self.day1, self.hotel_request(**stay))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_changed_request_must_fit_the_offer(self):
        self.hotel.end = at(self.first_day, 11)
        self.hotel.save()
        self.apply(self.anna, self.day1, self.hotel_request(departure=None))
        request = AccommodationRequest.objects.get()

        response = self.client.patch(
            reverse("accommodation-request", args=[request.pk]),
            {"departure": str(self.first_day + timedelta(days=1))},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("departure", response.data)

    def test_admin_added_application_links_the_request(self):
        self.apply(self.anna, self.day1, self.hotel_request())
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            reverse("event-applications", args=[self.event.pk]),
            {"user": self.anna.referee.pk, "competition": self.day2.pk},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        application = Application.objects.get(pk=response.data["id"])
        self.assertIsNotNone(application.accommodation_request)


class TestOwnRequest(AccommodationTestCase):
    def setUp(self):
        super().setUp()
        self.apply(self.anna, self.day1, self.hotel_request())
        self.request = AccommodationRequest.objects.get()
        self.url = reverse("accommodation-request", args=[self.request.pk])

    def test_event_shows_own_request(self):
        response = self.client.get(reverse("event-detail", args=[self.event.pk]))

        own = response.data["own_accommodation_request"]
        self.assertEqual(own["accommodation_name"], "Hotel")
        self.assertTrue(own["can_edit"])
        self.assertEqual(response.data["accommodations"][0]["name"], "Hotel")

    def test_referee_changes_request(self):
        response = self.client.patch(
            self.url, {"accommodation": None, "remark": ""}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.request.refresh_from_db()
        self.assertIsNone(self.request.accommodation)

    def test_others_cannot_see_it(self):
        self.client.force_authenticate(self.ben)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_locked_once_invited(self):
        invitation = save_invitation(self.day1, [self.anna.referee], "Invitation")
        send_invitation(invitation, self.admin, email=False)
        self.client.force_authenticate(self.anna)

        response = self.client.patch(self.url, {"remark": "x"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(self.client.get(self.url).data["can_edit"])

    def test_dropped_when_last_application_is_withdrawn(self):
        self.apply(self.anna, self.day2)
        first, second = Application.objects.order_by("pk")

        cancel_application(first)
        self.assertTrue(AccommodationRequest.objects.exists())
        cancel_application(second)
        self.assertFalse(AccommodationRequest.objects.exists())

    def test_dropped_when_admin_cancels(self):
        application = Application.objects.get()
        self.client.force_authenticate(self.admin)

        response = self.client.patch(
            reverse("event-application-detail", args=[self.event.pk, application.pk]),
            {"status": Application.Status.CANCELLED},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(AccommodationRequest.objects.exists())


class TestRequestAfterReactivation(AccommodationTestCase):
    """
    A withdrawn application loses its request; selected again, its referee
    makes a new one.
    """

    def setUp(self):
        super().setUp()
        self.apply(self.anna, self.day1, self.hotel_request())
        self.application = Application.objects.get()
        cancel_application(self.application)
        self.url = reverse("event-own-accommodation-request", args=[self.event.pk])

    def make_request(self, user, **kwargs):
        self.client.force_authenticate(user)
        return self.client.post(self.url, self.hotel_request(**kwargs), format="json")

    def test_withdrawing_dropped_the_request(self):
        self.assertFalse(AccommodationRequest.objects.exists())

    def test_referee_requests_again_once_selected_in_the_invitation(self):
        save_invitation(self.day1, [self.anna.referee], "Invitation")
        self.application.refresh_from_db()
        self.assertNotIn(
            self.application.status,
            (Application.Status.CANCELLED, Application.Status.DECLINED),
        )

        response = self.make_request(self.anna)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        request = AccommodationRequest.objects.get()
        self.assertEqual(
            (request.referee, request.event), (self.anna.referee, self.event)
        )
        self.application.refresh_from_db()
        self.assertEqual(self.application.accommodation_request, request)
        self.client.force_authenticate(self.anna)
        event = self.client.get(reverse("event-detail", args=[self.event.pk])).data
        self.assertEqual(event["own_accommodation_request"]["id"], request.pk)

    def test_referee_requests_again_once_an_admin_reactivates(self):
        self.client.force_authenticate(self.admin)
        changed = self.client.patch(
            reverse("application-manage", args=[self.application.pk]),
            {"status": Application.Status.APPLIED},
            format="json",
        )
        self.assertEqual(changed.status_code, status.HTTP_200_OK, changed.data)

        response = self.make_request(self.anna)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_stay_must_fit_the_offer(self):
        save_invitation(self.day1, [self.anna.referee], "Invitation")
        early = self.first_day - timedelta(days=5)

        response = self.make_request(self.anna, departure=str(early))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("departure", response.data)

    def test_refused_once_the_invitation_is_sent(self):
        invitation = save_invitation(self.day1, [self.anna.referee], "Invitation")
        send_invitation(invitation, self.admin, email=False)

        response = self.make_request(self.anna)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("already invited", str(response.data["accommodation"][0]))
        self.assertFalse(AccommodationRequest.objects.exists())

    def test_applying_for_another_day_once_invited_asks_for_none(self):
        invitation = save_invitation(self.day1, [self.anna.referee], "Invitation")
        send_invitation(invitation, self.admin, email=False)

        response = self.apply(self.anna, self.day2, self.hotel_request())

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertFalse(AccommodationRequest.objects.exists())

    def test_refused_without_an_active_application(self):
        response = self.make_request(self.anna)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(AccommodationRequest.objects.exists())

    def test_refused_when_there_is_one_already(self):
        self.apply(self.anna, self.day2, self.hotel_request())

        response = self.make_request(self.anna)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(AccommodationRequest.objects.count(), 1)


class TestReactivationLinksTheRequest(AccommodationTestCase):
    def test_selected_again_points_to_the_current_request(self):
        self.apply(self.anna, self.day1, self.hotel_request())
        first = Application.objects.get()
        cancel_application(first)
        self.apply(self.anna, self.day2, self.hotel_request(remark="New"))
        request = AccommodationRequest.objects.get()

        save_invitation(self.day1, [self.anna.referee], "Invitation")

        first.refresh_from_db()
        self.assertEqual(first.accommodation_request, request)


class TestOffersInEventForm(AccommodationTestCase):
    def form_data(self):
        self.client.force_authenticate(self.admin)
        data = self.client.get(reverse("event-edit", args=[self.event.pk])).data
        for competition in data["competitions"]:
            for field in ("event", "created", "modified"):
                competition.pop(field)
        return {
            "name": data["name"],
            "info": data["info"],
            "location": data["location"],
            "competitions": data["competitions"],
            "accommodations": data["accommodations"],
        }

    def save(self, data):
        return self.client.put(
            reverse("event-edit", args=[self.event.pk]), data, format="json"
        )

    def test_adds_changes_and_removes_offers(self):
        data = self.form_data()
        old_address = self.hotel.address_id
        data["accommodations"][0]["name"] = "Grand Hotel"
        data["accommodations"][0]["address"]["street"] = "Lake Street"
        data["accommodations"].append(
            {
                "name": "Hostel",
                "type": Accommodation.RoomType.DORM,
                "start": "2030-05-01T15:00",
                "end": "2030-05-03T10:00",
                "info": "",
                "address": {"street": "Station Road", "city": "Bern"},
            }
        )

        response = self.save(data)

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        names = sorted(self.event.accommodations.values_list("name", flat=True))
        self.assertEqual(names, ["Grand Hotel", "Hostel"])
        hostel = self.event.accommodations.get(name="Hostel")
        self.assertEqual(
            timezone.localtime(hostel.start).isoformat(), "2030-05-01T15:00:00+02:00"
        )
        self.hotel.refresh_from_db()
        self.assertEqual(self.hotel.address.street, "Lake Street")
        self.assertFalse(Address.objects.filter(pk=old_address).exists())

        data = self.form_data()
        data["accommodations"] = []
        self.assertEqual(self.save(data).status_code, status.HTTP_200_OK)
        self.assertFalse(self.event.accommodations.exists())

    def test_requested_offer_cannot_be_removed(self):
        self.apply(self.anna, self.day1, self.hotel_request())
        data = self.form_data()
        data["accommodations"] = []

        response = self.save(data)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(self.event.accommodations.exists())

    def test_names_unique(self):
        data = self.form_data()
        data["accommodations"].append({**data["accommodations"][0], "id": None})

        response = self.save(data)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_form_without_accommodations_keeps_them(self):
        data = self.form_data()
        del data["accommodations"]

        self.assertEqual(self.save(data).status_code, status.HTTP_200_OK)
        self.assertTrue(self.event.accommodations.exists())


class TestBookingList(AccommodationTestCase):
    def setUp(self):
        super().setUp()
        self.apply(self.anna, self.day1, self.hotel_request())
        self.apply(self.ben, self.day1, self.hotel_request(remark=""))
        carl = member_of("carl", "Region 1")
        self.apply(carl, self.day1, {"accommodation": None})
        referees = [self.anna.referee, carl.referee]
        invitation = save_invitation(self.day1, referees, "Invitation")
        send_invitation(invitation, self.admin, email=False)
        self.client.force_authenticate(self.admin)

    def url(self, suffix=""):
        name = "event-accommodation-" + (suffix or "requests")
        return reverse(name, args=[self.event.pk])

    def test_lists_only_invited_referees_with_an_offer(self):
        response = self.client.get(self.url())

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([r["name"] for r in response.data], [self.anna.referee.name])

    def test_csv(self):
        response = self.client.get(self.url("csv"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("attachment", response["Content-Disposition"])
        rows = list(csv.reader(io.StringIO(response.content.decode())))
        self.assertEqual(rows[0][0], "Name")
        self.assertEqual(rows[1][:2], [self.anna.referee.name, "Hotel"])
        self.assertEqual(len(rows), 2)

    def test_csv_does_not_turn_text_into_formulas(self):
        user = self.anna
        user.first_name = '=HYPERLINK("https://evil.example")'
        user.save()
        AccommodationRequest.objects.filter(referee=user.referee).update(
            remark="@SUM(1+1)"
        )

        response = self.client.get(self.url("csv"))

        rows = list(csv.reader(io.StringIO(response.content.decode())))
        self.assertTrue(rows[1][0].startswith("'=HYPERLINK"))
        self.assertEqual(rows[1][5], "'@SUM(1+1)")

    def test_email_to_users_and_addresses_is_not_saved(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.url("email"),
                {
                    "users": [self.ben.pk],
                    "emails": ["booking@hotel.example", "BEN@example.com"],
                    "message": "Please book",
                },
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.data["recipients"], ["ben@example.com", "booking@hotel.example"]
        )
        self.assertEqual(len(mail.outbox), 2)
        message = mail.outbox[1]
        self.assertIn("Swiss Open", message.subject)
        self.assertIn("Please book", message.body)
        self.assertIn(self.anna.referee.name, message.body)
        self.assertEqual(message.reply_to, ["admin@example.com"])
        self.assertEqual(message.attachments[0][2], "text/csv")

    def test_email_goes_out_in_the_background(self):
        with self.captureOnCommitCallbacks() as callbacks:
            response = self.client.post(
                self.url("email"), {"emails": ["booking@hotel.example"]}, format="json"
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["recipients"], ["booking@hotel.example"])
        # Nothing is sent while the request runs, only by the task afterwards.
        self.assertEqual(mail.outbox, [])
        with mock.patch("competition.tasks.send_accommodation_mails.delay") as delay:
            for callback in callbacks:
                callback()
        delay.assert_called_once_with(
            self.event.pk, self.admin.pk, [], ["booking@hotel.example"], ""
        )

    def test_task_builds_the_mails_when_it_runs(self):
        send_accommodation_mails(
            self.event.pk, self.admin.pk, [self.ben.pk], ["booking@hotel.example"]
        )

        self.assertEqual(
            [m.to for m in mail.outbox],
            [["ben@example.com"], ["booking@hotel.example"]],
        )
        self.assertIn(self.anna.referee.name, mail.outbox[0].body)

    def test_task_of_a_removed_event_sends_nothing(self):
        send_accommodation_mails(0, self.admin.pk, [], ["booking@hotel.example"])

        self.assertEqual(mail.outbox, [])

    def test_email_needs_a_recipient(self):
        response = self.client.post(self.url("email"), {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(mail.outbox, [])

    def test_only_admins_and_invitors(self):
        observer = member_of("observer", "Region 1 Observer")
        for user in (self.anna, observer, make_user("nobody")):
            with self.subTest(user=user.username):
                self.client.force_authenticate(user)
                self.assertEqual(self.client.get(self.url()).status_code, 403)
                self.assertEqual(self.client.get(self.url("csv")).status_code, 403)

    def test_event_tells_who_may_manage_the_requests(self):
        detail = reverse("event-detail", args=[self.event.pk])
        self.assertTrue(self.client.get(detail).data["can_manage_accommodation"])
        self.client.force_authenticate(self.ben)
        self.assertFalse(self.client.get(detail).data["can_manage_accommodation"])

    def test_invitation_page_shows_requests(self):
        response = self.client.get(
            reverse("competition-invitation", args=[self.day1.pk])
        )

        self.assertTrue(response.data["competition"]["has_accommodation"])
        by_name = {a["name"]: a for a in response.data["applications"]}
        request = by_name[self.anna.referee.name]["accommodation_request"]
        self.assertEqual(request["accommodation_name"], "Hotel")
        self.assertEqual(request["remark"], "Vegetarian")
