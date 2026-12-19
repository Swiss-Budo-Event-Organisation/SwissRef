"""Only the endpoints of known push services are subscribed and sent to."""

from unittest import mock

from django.test import SimpleTestCase
from django.test import TestCase
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from push.endpoints import is_allowed
from push.models import PushSubscription
from push.tasks import TIMEOUT
from push.tasks import send_push
from ref_sys.tests.factories import make_user

SERVICES = [
    "https://fcm.googleapis.com/fcm/send/abc",
    "https://updates.push.services.mozilla.com/wpush/v2/abc",
    "https://web.push.apple.com/abc",
    "https://db5p.notify.windows.com/?token=abc",
]
REFUSED = [
    "http://fcm.googleapis.com/fcm/send/abc",
    "https://internal.example/x",
    "https://169.254.169.254/latest/meta-data",
    "https://localhost/x",
    "https://fcm.googleapis.com.evil.example/x",
    "https://evilfcm.googleapis.com/x",
    "https://notify.windows.com.evil.example/x",
    "https://user@fcm.googleapis.com/x",
    "https://fcm.googleapis.com:8443/x",
    "https://fcm.googleapis.com:bad/x",
    "https:///x",
    "",
]


class TestIsAllowed(SimpleTestCase):
    def test_push_services(self):
        for endpoint in SERVICES:
            with self.subTest(endpoint=endpoint):
                self.assertTrue(is_allowed(endpoint))

    def test_everything_else(self):
        for endpoint in REFUSED:
            with self.subTest(endpoint=endpoint):
                self.assertFalse(is_allowed(endpoint))

    def test_hosts_are_a_setting(self):
        endpoint = "https://push.other.example/x"
        self.assertFalse(is_allowed(endpoint))
        with override_settings(PUSH_ALLOWED_HOSTS=["push.other.example"]):
            self.assertTrue(is_allowed(endpoint))


class TestSubscribe(APITestCase):
    def setUp(self):
        self.client.force_authenticate(make_user("anna"))

    def post(self, endpoint):
        return self.client.post(
            reverse("push-subscriptions"),
            {"endpoint": endpoint, "keys": {"p256dh": "key", "auth": "auth"}},
            format="json",
        )

    @override_settings(VAPID_PRIVATE_KEY="k", VAPID_PUBLIC_KEY="p", VAPID_SUBJECT="s")
    def test_only_known_push_services(self):
        for endpoint in SERVICES:
            with self.subTest(endpoint=endpoint):
                self.assertIn(self.post(endpoint).status_code, (200, 201))
        for endpoint in REFUSED[:-1]:
            with self.subTest(endpoint=endpoint):
                response = self.post(endpoint)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("endpoint", response.data)
        self.assertEqual(PushSubscription.objects.count(), len(SERVICES))


@override_settings(VAPID_PRIVATE_KEY="k", VAPID_PUBLIC_KEY="p", VAPID_SUBJECT="s")
class TestSend(TestCase):
    def subscription(self, endpoint):
        return PushSubscription.objects.create(
            user=make_user("anna"), endpoint=endpoint, p256dh="k", auth="a"
        )

    @mock.patch("push.tasks.webpush")
    def test_subscription_of_an_unknown_host_is_deleted_not_sent_to(self, webpush):
        subscription = self.subscription("https://internal.example/x")

        sent = send_push.run([subscription.pk], {"title": "Hi"})

        self.assertEqual(sent, 0)
        webpush.assert_not_called()
        self.assertFalse(PushSubscription.objects.exists())

    @mock.patch("push.tasks.webpush")
    def test_sent_with_a_timeout_and_without_redirects(self, webpush):
        subscription = self.subscription(SERVICES[0])

        send_push.run([subscription.pk], {"title": "Hi"})

        kwargs = webpush.call_args.kwargs
        self.assertEqual(kwargs["timeout"], TIMEOUT)
        session = kwargs["requests_session"]
        with mock.patch("requests.Session.request") as request:
            session.post("https://fcm.googleapis.com/x")
        self.assertIs(request.call_args.kwargs["allow_redirects"], False)
