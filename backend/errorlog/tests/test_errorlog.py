from django.test import Client
from django.test import TestCase
from django.test import override_settings
from django.urls import path
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework.views import APIView

from errorlog.models import ErrorLog
from errorlog.redact import redact
from ref_sys import urls as project_urls
from ref_sys.tests.factories import make_user


class Boom(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request, token="x"):
        raise RuntimeError("secret internals")


urlpatterns = [
    path("api/boom/", Boom.as_view()),
    path("api/boom/<str:token>/", Boom.as_view()),
    *project_urls.urlpatterns,
]
handler500 = "api.errors.server_error"


def boom(client, url="/api/boom/", data=None):
    with override_settings(ROOT_URLCONF="errorlog.tests.test_errorlog"):
        with TestCase.assertLogs(TestCase(), "django.request", level="ERROR"):
            return client.post(url, data or {}, content_type="application/json")


class RecordTests(TestCase):
    def test_error_is_recorded_and_the_answer_is_generic(self):
        response = boom(
            Client(raise_request_exception=False),
            data={"name": "x", "password": "hunter2", "nested": {"mfa_code": "123456"}},
        )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Server error."})
        self.assertNotIn(b"secret internals", response.content)
        error = ErrorLog.objects.get()
        self.assertEqual(error.method, "POST")
        self.assertEqual(error.endpoint, "/api/boom/")
        self.assertEqual(error.error_type, "RuntimeError")
        self.assertIn("secret internals", error.message)
        self.assertIn("Traceback", error.error_stack)
        self.assertEqual(
            error.payload["body"],
            {"name": "x", "password": "[hidden]", "nested": {"mfa_code": "[hidden]"}},
        )
        self.assertIsNone(error.user)

    def test_token_in_the_path_is_masked(self):
        boom(Client(raise_request_exception=False), "/api/boom/abc123/")
        self.assertEqual(ErrorLog.objects.get().endpoint, "/api/boom/<token>/")

    def test_expected_errors_are_not_recorded(self):
        client = APIClient()
        client.force_authenticate(make_user("someone"))
        self.assertEqual(client.get("/api/errors/").status_code, 403)
        self.assertEqual(client.get("/api/nothing-here/").status_code, 404)
        self.assertEqual(ErrorLog.objects.count(), 0)

    def test_redact_cuts_long_texts_and_lists(self):
        out = redact({"a": "x" * 5000, "b": list(range(500))})
        self.assertEqual(len(out["a"]), 1001)
        self.assertEqual(len(out["b"]), 100)


class ApiTests(TestCase):
    def setUp(self):
        self.staff = make_user("staff", is_staff=True)
        self.other = make_user("other", is_staff=True)
        self.client = APIClient()
        self.client.force_authenticate(self.staff)
        self.errors = [
            ErrorLog.objects.create(
                method="POST",
                endpoint=f"/api/thing/{i}/",
                error_type="ValueError" if i % 2 else "KeyError",
                message=f"bad {i}",
                error_stack="stack",
                payload={"i": i},
            )
            for i in range(25)
        ]

    def test_access(self):
        urls = [
            reverse("error-log"),
            reverse("error-log-detail", args=[self.errors[0].pk]),
        ]
        client = APIClient()
        client.force_authenticate(make_user("referee"))
        for url in urls:
            self.assertEqual(APIClient().get(url).status_code, 401, url)
            self.assertEqual(client.get(url).status_code, 403, url)
        read = reverse("error-log-read", args=[self.errors[0].pk])
        self.assertEqual(client.post(read).status_code, 403)

    def test_list_pages_of_20_without_details(self):
        data = self.client.get(reverse("error-log")).json()
        self.assertEqual(len(data["results"]), 20)
        self.assertEqual(data["results"][0]["id"], self.errors[-1].pk)
        self.assertNotIn("error_stack", data["results"][0])
        self.assertNotIn("payload", data["results"][0])
        more = self.client.get(
            reverse("error-log"), {"before": data["next_before"]}
        ).json()
        self.assertEqual(len(more["results"]), 5)
        self.assertIsNone(more["next_before"])

    def test_filters(self):
        url = reverse("error-log")
        self.assertEqual(
            len(self.client.get(url, {"search": "keyerror"}).json()["results"]), 13
        )
        self.assertEqual(
            len(self.client.get(url, {"search": "bad 7"}).json()["results"]), 1
        )
        self.assertEqual(self.client.get(url, {"status": "read"}).json()["results"], [])
        self.assertEqual(self.client.get(url, {"status": "x"}).status_code, 400)
        self.assertEqual(
            self.client.get(url, {"since": "2999-01-01"}).json()["results"], []
        )
        self.assertEqual(self.client.get(url, {"until": "nonsense"}).status_code, 400)

    def test_detail_has_payload_and_stack(self):
        data = self.client.get(
            reverse("error-log-detail", args=[self.errors[0].pk])
        ).json()
        self.assertEqual(data["error_stack"], "stack")
        self.assertEqual(data["payload"], {"i": 0})

    def test_mark_read_once(self):
        url = reverse("error-log-read", args=[self.errors[0].pk])
        first = self.client.post(url)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["read_by"]["id"], self.staff.pk)
        self.assertIsNotNone(first.json()["read_at"])
        other = APIClient()
        other.force_authenticate(self.other)
        second = other.post(url)
        self.assertEqual(second.status_code, 409)
        error = ErrorLog.objects.get(pk=self.errors[0].pk)
        self.assertEqual(error.read_by, self.staff)
        # It can still be looked at, and filtered as read.
        self.assertEqual(
            other.get(reverse("error-log-detail", args=[error.pk])).status_code, 200
        )
        read = other.get(reverse("error-log"), {"status": "read"}).json()["results"]
        self.assertEqual([e["id"] for e in read], [error.pk])

    def test_read_by_name_stays_after_deletion(self):
        self.client.post(reverse("error-log-read", args=[self.errors[0].pk]))
        self.staff.delete()
        error = ErrorLog.objects.get(pk=self.errors[0].pk)
        self.assertIsNone(error.read_by)
        self.assertEqual(error.read_by_repr, "staff")


class UserFacingTests(TestCase):
    def test_only_user_facing_errors_have_a_message_for_the_user(self):
        from api.errors import UserFacingError
        from competition.expense_flow import ExpenseFlowError

        self.assertTrue(issubclass(ExpenseFlowError, UserFacingError))
        self.assertEqual(ExpenseFlowError("Not now.").message, "Not now.")
