"""Applications of deleted events are no longer shown to the referee (#89)."""

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from competition.models import Application
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user


class TestApplicationsOfDeletedEvents(APITestCase):
    def setUp(self):
        invitor = make_user("invitor").referee
        self.user = make_user("jane")
        self.kept = make_competition(make_event("Kept"), invitor)
        self.gone = make_competition(make_event("Gone"), invitor)
        self.kept_application = Application.objects.create(
            user=self.user.referee, competition=self.kept
        )
        self.gone_application = Application.objects.create(
            user=self.user.referee, competition=self.gone
        )
        self.gone.event.mark_deleted()
        self.client.force_authenticate(self.user)

    def test_left_out_of_own_applications(self):
        response = self.client.get(reverse("application-create-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [a["id"] for a in response.data["results"]], [self.kept_application.pk]
        )

    def test_not_found_by_id(self):
        pk = self.gone_application.pk
        for method, url in (
            ("get", reverse("application-invitation", args=[pk])),
            ("post", reverse("application-cancel", args=[pk])),
        ):
            with self.subTest(url=url):
                response = getattr(self.client, method)(url)
                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_kept_in_the_database(self):
        self.assertTrue(
            Application.objects.filter(pk=self.gone_application.pk).exists()
        )

    def test_shown_again_once_restored(self):
        self.gone.event.status = self.gone.event.Status.ACTIVE
        self.gone.event.save()
        response = self.client.get(reverse("application-create-list"))
        self.assertEqual(response.data["count"], 2)

    def test_cannot_apply_for_a_deleted_event(self):
        other = make_competition(self.gone.event, self.kept.invitor)
        response = self.client.post(
            reverse("application-create-list"),
            {"user": self.user.referee.pk, "competition": other.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["competition"], ["This event was deleted."])
