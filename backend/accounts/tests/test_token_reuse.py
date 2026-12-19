"""A refresh token that was used already ends its login (accounts.token_strategy)."""

from allauth.usersessions.models import UserSession
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from accounts.refresh_cookie import COOKIE_NAME
from accounts.tests.test_other_sessions import REFRESH
from accounts.tests.test_other_sessions import Device
from ref_sys.tests.factories import make_user


def refresh_with(token):
    """A refresh request that carries the token in its body, like a thief's."""
    return APIClient().post(REFRESH, {"refresh_token": token}, format="json")


class TestReusedRefreshToken(TestCase):
    def setUp(self):
        # Rate limits and the grace of rotated tokens are kept in the cache.
        cache.clear()
        make_user("john")
        make_user("jane")

    def rotate(self, device):
        """Refresh the device's token; returns the token it had, and the answer."""
        old = device.client.cookies[COOKIE_NAME].value
        response = device.refresh()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.json())
        return old, response

    def used_up_token(self, device):
        """A refresh token of the device that was rotated more than the grace ago."""
        old, _response = self.rotate(device)
        cache.clear()
        return old

    def test_a_used_token_ends_the_login(self):
        device = Device()
        old = self.used_up_token(device)
        self.assertTrue(device.can_use_the_api())

        response = refresh_with(old)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        # The owner's newer token and access token are gone too.
        self.assertFalse(device.can_use_the_api())
        self.assertNotEqual(device.refresh().status_code, status.HTTP_200_OK)
        self.assertFalse(Session.objects.exists())
        self.assertFalse(UserSession.objects.exists())

    def test_other_logins_of_the_user_stay(self):
        this, other = Device(), Device()
        old = self.used_up_token(this)

        refresh_with(old)

        self.assertFalse(this.can_use_the_api())
        self.assertTrue(other.can_use_the_api())
        self.assertEqual(other.refresh().status_code, status.HTTP_200_OK)

    def test_a_retry_just_after_the_refresh_is_not_a_theft(self):
        device = Device()
        old, _response = self.rotate(device)

        response = refresh_with(old)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(device.can_use_the_api())
        self.assertEqual(device.refresh().status_code, status.HTTP_200_OK)

    def test_tokens_that_are_not_valid_end_nothing(self):
        device = Device()
        old = self.used_up_token(device)
        forged = old[:-6] + "AAAAAA"

        for token in (forged, "garbage"):
            with self.subTest(token=token):
                self.assertEqual(
                    refresh_with(token).status_code, status.HTTP_400_BAD_REQUEST
                )
        self.assertTrue(device.can_use_the_api())

    def test_the_current_token_is_used_up_by_refreshing_it(self):
        device = Device()
        current = device.client.cookies[COOKIE_NAME].value
        self.assertEqual(device.refresh().status_code, status.HTTP_200_OK)
        cache.clear()

        refresh_with(current)

        self.assertFalse(device.can_use_the_api())
