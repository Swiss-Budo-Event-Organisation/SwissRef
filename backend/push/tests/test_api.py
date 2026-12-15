from django.contrib.auth.models import Permission
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from push.models import Notification
from push.models import PushSubscription
from ref_sys.tests.factories import make_user

KEYS = {
    "VAPID_PUBLIC_KEY": "public-key",
    "VAPID_PRIVATE_KEY": "private-key",
    "VAPID_SUBJECT": "mailto:office@example.ch",
}
ENDPOINT = "https://push.example.com/send/abc"


def subscription(endpoint=ENDPOINT):
    return {"endpoint": endpoint, "keys": {"p256dh": "p256dh-key", "auth": "auth-key"}}


@override_settings(**KEYS)
class TestPushApi(APITestCase):
    def setUp(self):
        self.user = make_user("anna")
        self.client.force_authenticate(self.user)

    def test_public_key(self):
        response = self.client.get(reverse("push-key"))
        self.assertEqual(response.data, {"public_key": "public-key"})

    @override_settings(VAPID_PRIVATE_KEY="")
    def test_no_key_while_push_is_off(self):
        response = self.client.get(reverse("push-key"))
        self.assertEqual(response.data, {"public_key": ""})
        response = self.client.post(
            reverse("push-subscriptions"), subscription(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(PushSubscription.objects.exists())

    def test_only_for_logged_in_users(self):
        self.client.force_authenticate(None)
        response = self.client.get(reverse("push-key"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_subscribe(self):
        response = self.client.post(
            reverse("push-subscriptions"),
            subscription(),
            format="json",
            HTTP_USER_AGENT="Firefox",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        saved = PushSubscription.objects.get()
        self.assertEqual(saved.user, self.user)
        self.assertEqual(
            saved.info,
            {
                "endpoint": ENDPOINT,
                "keys": {"p256dh": "p256dh-key", "auth": "auth-key"},
            },
        )
        self.assertEqual(saved.user_agent, "Firefox")

    def test_device_belongs_to_the_last_user(self):
        other = make_user("bert")
        PushSubscription.objects.create(
            user=other, endpoint=ENDPOINT, p256dh="old", auth="old"
        )
        response = self.client.post(
            reverse("push-subscriptions"), subscription(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        saved = PushSubscription.objects.get()
        self.assertEqual(saved.user, self.user)
        self.assertEqual(saved.p256dh, "p256dh-key")

    def test_endpoint_must_be_https(self):
        response = self.client.post(
            reverse("push-subscriptions"),
            subscription("http://push.example.com/send/abc"),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("endpoint", response.data)

    def test_keys_are_required(self):
        response = self.client.post(
            reverse("push-subscriptions"), {"endpoint": ENDPOINT}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("keys", response.data)

    def test_unsubscribe_only_own_devices(self):
        PushSubscription.objects.create(
            user=self.user, endpoint=ENDPOINT, p256dh="a", auth="b"
        )
        other = PushSubscription.objects.create(
            user=make_user("bert"),
            endpoint="https://push.example.com/send/other",
            p256dh="a",
            auth="b",
        )
        for endpoint in (ENDPOINT, other.endpoint):
            response = self.client.delete(
                reverse("push-subscriptions"), {"endpoint": endpoint}, format="json"
            )
            self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(list(PushSubscription.objects.all()), [other])


class TestNotifications(APITestCase):
    def setUp(self):
        self.user = make_user("anna")
        self.client.force_authenticate(self.user)
        self.url = reverse("notifications", args=["push"])

    def keys(self, response, subscribed=None):
        return [
            item["key"]
            for item in response.data
            if subscribed is None or item["subscribed"] == subscribed
        ]

    def test_none_chosen_at_first(self):
        response = self.client.get(self.url)
        self.assertEqual(
            self.keys(response),
            [
                "invitations",
                "applications",
                "attendance",
                "weekly_invitations",
                "due_invitations",
                "expenses",
                "expenses_review",
            ],
        )
        self.assertEqual(self.keys(response, subscribed=True), [])
        self.assertEqual(response.data[0]["name"], "Invitations")

    def test_approvers_are_also_offered_pending_accounts(self):
        self.user.user_permissions.add(
            Permission.objects.get(codename="approve_account")
        )
        self.assertIn("pending_accounts", self.keys(self.client.get(self.url)))

    def test_choose(self):
        response = self.client.put(
            self.url, {"subscribed": ["invitations", "attendance"]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.keys(response, subscribed=True), ["invitations", "attendance"]
        )
        self.assertEqual(
            sorted(self.user.notifications.values_list("key", flat=True)),
            ["attendance", "invitations"],
        )

        response = self.client.put(
            self.url, {"subscribed": ["applications"]}, format="json"
        )
        self.assertEqual(self.keys(response, subscribed=True), ["applications"])
        self.assertEqual(
            list(
                Notification.objects.get(
                    key="applications", channel="push"
                ).subscribers.all()
            ),
            [self.user],
        )

    def test_only_the_offered_ones(self):
        response = self.client.put(
            self.url, {"subscribed": ["pending_accounts", "nonsense"]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(self.user.notifications.exists())

    def test_only_for_logged_in_users(self):
        self.client.force_authenticate(None)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_e_mails_are_chosen_apart(self):
        url = reverse("notifications", args=["email"])
        response = self.client.get(url)
        self.assertEqual(
            self.keys(response),
            [
                "attendance",
                "weekly_invitations",
                "due_invitations",
                "expenses",
                "expenses_review",
            ],
        )
        self.client.put(url, {"subscribed": ["attendance"]}, format="json")
        self.client.put(self.url, {"subscribed": ["invitations"]}, format="json")
        self.assertEqual(
            sorted(self.user.notifications.values_list("key", "channel")),
            [("attendance", "email"), ("invitations", "push")],
        )
        # Invitations are e-mailed anyway; there is no e-mail kind for them.
        response = self.client.put(url, {"subscribed": ["invitations"]}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unknown_channel(self):
        response = self.client.get(reverse("notifications", args=["fax"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
