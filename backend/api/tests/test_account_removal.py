"""
What removing access has to take with it: logins that are open already, and on
anonymisation everything stored to log in or to reach the user.
"""

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.urls import reverse
from django.utils import timezone

from accounts import deletion
from api.tests.test_auth import APP
from api.tests.test_auth import AllauthClient
from push.models import PushSubscription
from ref_sys.tests.factories import make_user


class OpenLoginTests(AllauthClient):
    """Tokens issued before an account was deactivated or deleted."""

    def use(self, tokens):
        """Status of an API request and of a refresh with the tokens."""
        self.client.cookies.clear()
        self.bearer(tokens["access_token"])
        request = self.client.get(reverse("event-list-future"))
        self.bearer()
        refresh = self.client.post(
            f"{APP}/tokens/refresh",
            {"refresh_token": tokens["refresh_token"]},
            format="json",
        )
        return request.status_code, refresh.status_code

    def assert_locked_out(self, remove):
        tokens = self.tokens(self.login())
        other = self.tokens(self.login())
        self.assertEqual(self.use(tokens), (200, 200))
        remove(self.user)
        request, refresh = self.use(other)
        self.assertIn(request, (401, 403))
        self.assertNotEqual(refresh, 200)

    def test_deactivation_ends_open_logins(self):
        self.assert_locked_out(lambda user: deletion.set_active(user, False))

    def test_deletion_ends_open_logins(self):
        self.assert_locked_out(lambda user: deletion.delete_account(user, notify=False))


class AnonymisationCleanupTests(AllauthClient):
    def fill(self, user, number):
        """Give the user everything that serves to log in or to reach them."""
        address = f"{user.username}@example.com"
        EmailAddress.objects.create(user=user, email=address, verified=True)
        Authenticator.objects.create(user=user, type=Authenticator.Type.TOTP, data={})
        PushSubscription.objects.create(
            user=user,
            endpoint=f"https://push.example.com/{number}",
            p256dh="key",
            auth="secret",
        )

    def test_removes_logins_and_addresses(self):
        other = make_user("jane")
        self.fill(self.user, 1)
        self.fill(other, 2)
        deletion.delete_account(self.user, notify=False)
        account = self.user.account
        account.confirmed_email = "john@example.com"
        account.pending_email = "new@example.com"
        account.pending_email_sent = timezone.now()
        account.save()

        deletion.anonymise(self.user)

        for model in (EmailAddress, Authenticator, PushSubscription):
            with self.subTest(model=model.__name__):
                self.assertFalse(model.objects.filter(user=self.user).exists())
                self.assertTrue(model.objects.filter(user=other).exists())
        account.refresh_from_db()
        self.assertEqual((account.confirmed_email, account.pending_email), ("", ""))
        self.assertIsNone(account.pending_email_sent)
