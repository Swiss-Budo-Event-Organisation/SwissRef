from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from calendars.models import CalendarFeed
from competition.models import Application
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user


def file_url(token):
    return reverse("calendar-feed-file", kwargs={"token": token})


class TestCalendarFeedApi(APITestCase):
    def setUp(self):
        self.user = make_user("anna")
        self.client.force_authenticate(self.user)
        invitor = make_user("invitor")
        competition = make_competition(make_event("Swiss Open"), invitor.referee)
        Application.objects.create(user=self.user.referee, competition=competition)

    def enable(self, enabled=True):
        return self.client.put(
            reverse("calendar-feed"), {"enabled": enabled}, format="json"
        )

    def fetch(self, url):
        self.client.force_authenticate(None)
        response = self.client.get(url)
        self.client.force_authenticate(self.user)
        return response

    def test_off_by_default(self):
        response = self.client.get(reverse("calendar-feed"))
        self.assertEqual(response.data, {"enabled": False, "url": None})

    def test_only_for_logged_in_users(self):
        self.client.force_authenticate(None)
        response = self.client.get(reverse("calendar-feed"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_turn_on(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.enable()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        feed = CalendarFeed.objects.get(user=self.user)
        self.assertTrue(response.data["enabled"])
        self.assertTrue(response.data["url"].endswith(file_url(feed.token)))
        self.assertIsNotNone(feed.built)

        response = self.fetch(response.data["url"])
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response["Content-Type"].startswith("text/calendar"))
        self.assertIn(b"SUMMARY:Swiss Open", response.content)

    def test_turned_off_returns_an_error(self):
        url = self.enable().data["url"]
        response = self.enable(False)
        self.assertEqual(response.data, {"enabled": False, "url": None})
        self.assertEqual(self.fetch(url).status_code, status.HTTP_404_NOT_FOUND)
        # Turned on again, the same URL works.
        self.assertEqual(self.enable().data["url"], url)
        self.assertEqual(self.fetch(url).status_code, status.HTTP_200_OK)

    def test_unknown_token(self):
        self.enable()
        response = self.fetch(file_url("not-a-token"))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_error_is_plain_text_not_browsable_api(self):
        url = self.enable().data["url"]
        self.enable(False)
        for accept in ("text/html", "application/json", "text/calendar"):
            response = self.client.get(url, HTTP_ACCEPT=accept)
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
            self.assertTrue(response["Content-Type"].startswith("text/plain"))
            self.assertNotIn(b"<", response.content)
            self.assertNotIn(b"Django REST", response.content)

    def test_deactivated_user(self):
        url = self.enable().data["url"]
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.fetch(url).status_code, status.HTTP_404_NOT_FOUND)

    def test_reset_replaces_the_url(self):
        old = self.enable().data["url"]
        response = self.client.post(reverse("calendar-feed-reset"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        new = response.data["url"]
        self.assertNotEqual(new, old)
        self.assertEqual(self.fetch(old).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.fetch(new).status_code, status.HTTP_200_OK)

    def test_tokens_are_long_and_unique(self):
        self.enable()
        other = make_user("ben")
        self.client.force_authenticate(other)
        self.enable()
        tokens = list(CalendarFeed.objects.values_list("token", flat=True))
        self.assertEqual(len(set(tokens)), 2)
        self.assertTrue(all(len(token) >= 40 for token in tokens))

    def test_only_own_feed(self):
        self.enable()
        other = make_user("ben")
        self.client.force_authenticate(other)
        response = self.client.get(reverse("calendar-feed"))
        self.assertEqual(response.data, {"enabled": False, "url": None})
        self.client.post(reverse("calendar-feed-reset"))
        self.assertTrue(CalendarFeed.objects.get(user=self.user).enabled)

    def test_invalid_input(self):
        response = self.client.put(reverse("calendar-feed"), {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @override_settings(CALENDAR_FEED_THROTTLE_RATE="2/hour")
    def test_throttled(self):
        url = self.enable().data["url"]
        self.assertEqual(self.fetch(url).status_code, status.HTTP_200_OK)
        self.assertEqual(self.fetch(url).status_code, status.HTTP_200_OK)
        self.assertEqual(self.fetch(url).status_code, status.HTTP_429_TOO_MANY_REQUESTS)
