"""Logging out the other sessions of a user (see accounts.other_sessions)."""

import time
from datetime import timedelta
from importlib import import_module

from allauth.usersessions.models import UserSession
from django.apps import apps
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from accounts.refresh_cookie import COOKIE_NAME
from accounts.refresh_cookie import EXPIRES_AT
from api.tests.helpers import admin_login_data
from api.tests.helpers import login_data
from ref_sys.tests.factories import make_user

APP = "/_allauth/app/v1"
REFRESH = f"{APP}/tokens/refresh"
OTHERS = f"{APP}/auth/sessions/others"


class Device:
    """A browser with the app open: its own cookies and access token."""

    def __init__(self, username="john"):
        self.client = APIClient()
        response = self.client.post(
            f"{APP}/auth/login", login_data(username), format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.json()
        self.access = response.json()["meta"]["access_token"]

    def get(self, path, access=None):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access or self.access}")
        return self.client.get(path)

    def can_use_the_api(self, access=None):
        return (
            self.get(reverse("event-list-future"), access).status_code
            == status.HTTP_200_OK
        )

    def refresh(self):
        self.client.credentials()
        return self.client.post(
            REFRESH, {}, format="json", HTTP_X_REQUESTED_WITH="XMLHttpRequest"
        )

    def end_other_sessions(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.access}")
        return self.client.delete(OTHERS)


class TestEndOtherSessions(TestCase):
    def setUp(self):
        # Rate limits are kept in the cache.
        cache.clear()
        self.user = make_user("john", is_staff=True, is_superuser=True)
        make_user("jane")

    def test_other_sessions_are_logged_out(self):
        this, other = Device(), Device()
        admin = APIClient()
        admin.post(reverse("account_login"), admin_login_data(next="/admin/"))
        self.assertEqual(admin.get(reverse("admin:index")).status_code, 200)

        response = this.end_other_sessions()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.json())

        # Neither the access token nor the refresh token of the other device
        # works any more, nor the admin's login.
        self.assertFalse(other.can_use_the_api())
        self.assertNotEqual(other.refresh().status_code, status.HTTP_200_OK)
        self.assertEqual(admin.get(reverse("admin:index")).status_code, 302)
        self.assertEqual(Session.objects.count(), 1)
        self.assertEqual(UserSession.objects.count(), 1)

    def test_this_device_gets_new_tokens(self):
        this = Device()
        old_access = this.access
        old_cookie = this.client.cookies[COOKIE_NAME].value

        response = this.end_other_sessions()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.json())
        meta = response.json()["meta"]
        self.assertNotIn("refresh_token", meta)
        self.assertIn(EXPIRES_AT, meta)
        cookie = response.cookies[COOKIE_NAME]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["path"], REFRESH)
        self.assertNotEqual(cookie.value, old_cookie)

        # The old tokens are revoked as well, the new ones work.
        self.assertFalse(this.can_use_the_api(old_access))
        self.assertTrue(this.can_use_the_api(meta["access_token"]))
        self.assertEqual(this.refresh().status_code, status.HTTP_200_OK)

        this.client.cookies[COOKIE_NAME] = old_cookie
        self.assertNotEqual(this.refresh().status_code, status.HTTP_200_OK)

    def test_this_session_is_recorded_under_its_new_key(self):
        this = Device()
        this.end_other_sessions()
        record = UserSession.objects.get()
        self.assertEqual(record.session_key, Session.objects.get().session_key)
        self.assertEqual(record.user, self.user)

    def test_sessions_of_other_users_stay(self):
        this, jane = Device(), Device("jane")
        this.end_other_sessions()
        self.assertTrue(jane.can_use_the_api())
        self.assertEqual(jane.refresh().status_code, status.HTTP_200_OK)

    def test_without_login_nothing_ends(self):
        other = Device()
        response = APIClient().delete(OTHERS)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertNotIn(COOKIE_NAME, response.cookies)
        self.assertTrue(other.can_use_the_api())


class TestSessionList(TestCase):
    """allauth's list of the user's sessions, each of which can be ended."""

    SESSIONS = f"{APP}/auth/sessions"

    def setUp(self):
        cache.clear()
        make_user("john")
        make_user("jane")

    def sessions(self, device):
        device.client.credentials(HTTP_AUTHORIZATION=f"Bearer {device.access}")
        response = device.client.get(self.SESSIONS)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.json())
        return response.json()["data"]

    def test_lists_the_sessions_of_the_user_and_marks_this_one(self):
        this, other = Device(), Device()
        Device("jane")
        sessions = self.sessions(this)
        self.assertEqual(len(sessions), 2)
        self.assertEqual([s["is_current"] for s in sessions].count(True), 1)
        current = [s["id"] for s in sessions if s["is_current"]]
        from_other = [s["id"] for s in self.sessions(other) if s["is_current"]]
        self.assertNotEqual(current, from_other)
        self.assertTrue(
            {"id", "ip", "user_agent", "created_at", "last_seen_at"} <= set(sessions[0])
        )

    def test_a_refresh_notes_the_last_use(self):
        this = Device()
        record = UserSession.objects.get()
        long_ago = timezone.now() - timedelta(days=3)
        UserSession.objects.update(last_seen_at=long_ago)
        # Requests with the access token don't write.
        self.assertTrue(this.can_use_the_api())
        record.refresh_from_db()
        self.assertEqual(record.last_seen_at, long_ago)
        self.assertEqual(self.sessions(this)[0]["last_seen_at"], long_ago.timestamp())

        self.assertEqual(this.refresh().status_code, status.HTTP_200_OK)
        record.refresh_from_db()
        self.assertAlmostEqual(record.last_seen_at.timestamp(), time.time(), delta=5)

    def test_ends_one_session(self):
        this, other, third = Device(), Device(), Device()
        target = UserSession.objects.get(session_key=self._key(other))
        this.client.credentials(HTTP_AUTHORIZATION=f"Bearer {this.access}")
        response = this.client.delete(
            self.SESSIONS, {"sessions": [target.pk]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.json())
        self.assertEqual(len(response.json()["data"]), 2)

        self.assertFalse(other.can_use_the_api())
        self.assertNotEqual(other.refresh().status_code, status.HTTP_200_OK)
        self.assertTrue(this.can_use_the_api())
        self.assertTrue(third.can_use_the_api())

    def test_cannot_end_the_session_of_someone_else(self):
        this, jane = Device(), Device("jane")
        target = UserSession.objects.get(user__username="jane")
        this.client.credentials(HTTP_AUTHORIZATION=f"Bearer {this.access}")
        response = this.client.delete(
            self.SESSIONS, {"sessions": [target.pk]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(jane.can_use_the_api())

    @staticmethod
    def _key(device):
        """The session key of a device, from its access token."""
        import jwt
        from allauth.headless.tokens.strategies.jwt.internal import session_key_from_sid

        payload = jwt.decode(device.access, options={"verify_signature": False})
        return session_key_from_sid(payload["sid"])


class TestExistingSessionsAreRecorded(TestCase):
    """Migration 0004 records the logins from before allauth.usersessions."""

    migration = import_module("accounts.migrations.0004_record_existing_sessions")

    def setUp(self):
        cache.clear()
        make_user("john")

    def test_existing_logins_are_recorded_and_can_be_ended(self):
        this, older = Device(), Device()
        UserSession.objects.all().delete()
        # Expired and anonymous sessions are left out.
        Session.objects.create(
            session_key="expired",
            session_data=Session.objects.encode({"_auth_user_id": "1"}),
            expire_date="2000-01-01T00:00Z",
        )
        anonymous = import_module("django.contrib.sessions.backends.db").SessionStore()
        anonymous["something"] = 1
        anonymous.save()

        self.migration.record_existing_sessions(apps, None)

        self.assertEqual(UserSession.objects.count(), 2)
        self.assertEqual(UserSession.objects.filter(ip="0.0.0.0").count(), 2)
        # Running it again adds nothing.
        self.migration.record_existing_sessions(apps, None)
        self.assertEqual(UserSession.objects.count(), 2)

        this.end_other_sessions()
        self.assertFalse(older.can_use_the_api())


class TestClearExpiredSessions(TestCase):
    def setUp(self):
        cache.clear()
        make_user("john")

    def test_expired_sessions_and_their_records_go(self):
        from accounts.tasks import clear_expired_sessions

        Device(), Device()
        session = Session.objects.order_by("expire_date").first()
        Session.objects.filter(pk=session.pk).update(expire_date="2000-01-01T00:00Z")

        self.assertEqual(clear_expired_sessions(), 1)

        self.assertFalse(Session.objects.filter(pk=session.pk).exists())
        self.assertFalse(UserSession.objects.filter(session_key=session.pk).exists())
        self.assertEqual(
            UserSession.objects.get().session_key, Session.objects.get().session_key
        )
