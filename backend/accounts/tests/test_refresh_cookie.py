"""The refresh token in an HttpOnly cookie (see accounts.refresh_cookie)."""

import time
from datetime import timedelta
from unittest import mock

from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.refresh_cookie import COOKIE_NAME
from accounts.refresh_cookie import EXPIRES_AT
from api.tests.helpers import login_data
from ref_sys.tests.factories import make_user

APP = "/_allauth/app/v1"
REFRESH = f"{APP}/tokens/refresh"


class TestRefreshTokenCookie(APITestCase):
    def setUp(self):
        # Rate limits are kept in the cache.
        cache.clear()
        make_user("john", "s3cret-Pa55word")

    def login(self):
        return self.client.post(f"{APP}/auth/login", login_data(), format="json")

    def refresh(self, data=None, **headers):
        return self.client.post(REFRESH, data or {}, format="json", **headers)

    def test_login_sets_the_cookie_instead_of_the_body(self):
        response = self.login()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.json())
        meta = response.json()["meta"]
        self.assertIn("access_token", meta)
        self.assertNotIn("refresh_token", meta)
        self.assertNotIn(response.cookies[COOKIE_NAME].value, response.content.decode())

        cookie = response.cookies[COOKIE_NAME]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Strict")
        self.assertEqual(cookie["path"], REFRESH)
        self.assertFalse(cookie["secure"])
        # It outlasts the browser, as long as the refresh token is valid.
        lifetime = 30 * 24 * 60 * 60
        self.assertAlmostEqual(int(cookie["max-age"]), lifetime, delta=5)
        self.assertAlmostEqual(meta[EXPIRES_AT], time.time() + lifetime, delta=5)

    @override_settings(REFRESH_TOKEN_COOKIE_SECURE=True)
    def test_cookie_is_secure_when_configured(self):
        self.assertTrue(self.login().cookies[COOKIE_NAME]["secure"])

    def test_refresh_reads_and_rotates_the_cookie(self):
        old = self.login().cookies[COOKIE_NAME].value
        response = self.refresh(HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.json())
        data = response.json()["data"]
        self.assertIn("access_token", data)
        self.assertNotIn("refresh_token", data)
        self.assertIn(EXPIRES_AT, data)
        new = response.cookies[COOKIE_NAME].value
        self.assertNotEqual(new, old)
        self.assertEqual(response.cookies[COOKIE_NAME]["path"], REFRESH)

        # The access token works, and the rotated cookie refreshes again.
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {data['access_token']}")
        self.assertEqual(
            self.client.get(reverse("event-list-future")).status_code,
            status.HTTP_200_OK,
        )
        self.client.credentials()
        again = self.refresh(HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(again.status_code, status.HTTP_200_OK)

    def test_refresh_from_the_cookie_needs_the_header(self):
        self.login()
        response = self.refresh()
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.json()["errors"][0]["code"], "csrf_header_missing")
        self.assertNotIn(COOKIE_NAME, response.cookies)

    def test_refresh_without_cookie_fails(self):
        response = self.refresh(HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertNotEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn(COOKIE_NAME, response.cookies)

    def test_refresh_token_in_the_body_moves_into_the_cookie(self):
        # A login from before the cookie, whose token the app still holds.
        token = self.login().cookies[COOKIE_NAME].value
        self.client.cookies.clear()
        response = self.refresh({"refresh_token": token})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.json())
        self.assertNotIn("refresh_token", response.json()["data"])
        self.assertTrue(response.cookies[COOKIE_NAME].value)

    def test_logout_deletes_the_cookie(self):
        access = self.login().json()["meta"]["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        response = self.client.delete(f"{APP}/auth/session")
        cookie = response.cookies[COOKIE_NAME]
        self.assertEqual(cookie.value, "")
        self.assertEqual(cookie["path"], REFRESH)
        self.assertEqual(int(cookie["max-age"]), 0)

        self.client.credentials()
        response = self.refresh(HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertNotEqual(response.status_code, status.HTTP_200_OK)

    def test_failed_login_sets_no_cookie(self):
        response = self.client.post(
            f"{APP}/auth/login",
            login_data(password="wrong"),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertNotIn(COOKIE_NAME, response.cookies)

    def test_other_responses_stay_as_they_are(self):
        response = self.client.get(f"{APP}/config")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn(COOKIE_NAME, response.cookies)


class TestCorsWithCredentials(APITestCase):
    @override_settings(
        CORS_ALLOW_ALL_ORIGINS=False, CORS_ALLOWED_ORIGINS=["http://frontend.test"]
    )
    def test_the_frontend_may_send_the_cookie(self):
        response = self.client.options(
            REFRESH,
            HTTP_ORIGIN="http://frontend.test",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type,x-requested-with",
        )
        self.assertEqual(
            response.headers["Access-Control-Allow-Origin"], "http://frontend.test"
        )
        self.assertEqual(response.headers["Access-Control-Allow-Credentials"], "true")
        self.assertIn(
            "x-requested-with", response.headers["Access-Control-Allow-Headers"]
        )


class TestLoginLifetime(APITestCase):
    """A login lasts until it has not been used for 30 days."""

    LIFETIME = 30 * 24 * 60 * 60

    def setUp(self):
        cache.clear()
        make_user("john", "s3cret-Pa55word")

    def session_expiry(self):
        session = Session.objects.get()
        return (session.expire_date - timezone.now()).total_seconds()

    def test_cookie_and_session_last_30_days(self):
        response = self.client.post(f"{APP}/auth/login", login_data(), format="json")
        self.assertAlmostEqual(
            int(response.cookies[COOKIE_NAME]["max-age"]), self.LIFETIME, delta=5
        )
        self.assertAlmostEqual(self.session_expiry(), self.LIFETIME, delta=5)

    def test_a_refresh_after_20_days_extends_the_login(self):
        self.client.post(f"{APP}/auth/login", login_data(), format="json")
        later = timezone.now() + timedelta(days=20)
        with (
            mock.patch("django.utils.timezone.now", return_value=later),
            mock.patch("time.time", return_value=later.timestamp()),
        ):
            response = self.client.post(
                REFRESH, {}, format="json", HTTP_X_REQUESTED_WITH="XMLHttpRequest"
            )
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            # Rotated: the new token and the session last 30 days from now.
            self.assertAlmostEqual(
                response.json()["data"][EXPIRES_AT],
                later.timestamp() + self.LIFETIME,
                delta=5,
            )
            expires = Session.objects.get().expire_date - later
            self.assertAlmostEqual(expires.total_seconds(), self.LIFETIME, delta=5)
