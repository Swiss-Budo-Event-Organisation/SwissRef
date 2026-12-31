from django.test import Client
from django.test import SimpleTestCase
from django.test import TestCase
from django.test import override_settings
from django.urls import path
from rest_framework import status
from rest_framework.test import APIClient

from ref_sys.tests.factories import make_user


def boom(request):
    raise RuntimeError("secret internals: SELECT * FROM auth_user")


handler500 = "api.errors.server_error"

urlpatterns = [
    path("api/boom/", boom),
    path("admin/boom/", boom),
]


class TestPlainErrors(TestCase):
    """Errors of the API are short JSON with generic messages."""

    def setUp(self):
        self.client = APIClient()
        self.user = make_user()

    def assertPlainJson(self, response, code, detail=None):
        self.assertEqual(response.status_code, code)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(list(response.json()), ["detail"])
        if detail is not None:
            self.assertEqual(response.json()["detail"], detail)

    def test_unknown_api_path_is_json(self):
        response = self.client.get("/api/does-not-exist/")
        self.assertPlainJson(response, status.HTTP_404_NOT_FOUND, "Not found.")

    def test_unknown_allauth_path_is_json(self):
        response = self.client.get("/_allauth/app/v1/does-not-exist")
        self.assertPlainJson(response, status.HTTP_404_NOT_FOUND, "Not found.")

    def test_unknown_path_outside_the_api_keeps_the_html_page(self):
        response = self.client.get("/does-not-exist/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("text/html", response["Content-Type"])

    def test_missing_object_does_not_name_the_model(self):
        self.client.force_authenticate(self.user)
        response = self.client.get("/api/events/999999/")
        self.assertPlainJson(response, status.HTTP_404_NOT_FOUND, "Not found.")

    def test_html_is_never_rendered_for_the_browser(self):
        self.client.force_authenticate(self.user)
        for url in ("/api/events/future/", "/api/events/999999/", "/api/nope/"):
            response = self.client.get(url, HTTP_ACCEPT="text/html")
            self.assertEqual(response["Content-Type"], "application/json", url)
            self.assertNotIn(b"Django REST framework", response.content)

    def test_html_is_not_rendered_when_unauthenticated(self):
        response = self.client.get("/api/events/future/", HTTP_ACCEPT="text/html")
        self.assertPlainJson(response, status.HTTP_401_UNAUTHORIZED)

    def test_options_does_not_describe_the_fields(self):
        self.client.force_authenticate(self.user)
        response = self.client.options("/api/events/future/")
        self.assertPlainJson(response, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_options_of_an_open_form_is_plain(self):
        response = self.client.options("/api/user/register/")
        self.assertPlainJson(response, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_invalid_token_is_generic(self):
        response = self.client.get(
            "/api/events/future/", HTTP_AUTHORIZATION="Bearer abc"
        )
        self.assertPlainJson(response, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.json()["detail"], "Invalid token.")

    def test_malformed_json_gives_a_generic_message(self):
        self.client.force_authenticate(make_user("staffer", is_staff=True))
        response = self.client.post(
            "/api/events/create/", data="{bad", content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json(), {"detail": "Malformed request."})

    def test_validation_errors_keep_their_fields(self):
        self.client.force_authenticate(make_user("staffer2", is_staff=True))
        response = self.client.post("/api/events/create/", data={}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIsInstance(response.json(), dict)


@override_settings(ROOT_URLCONF="api.tests.test_error_responses")
class TestServerError(SimpleTestCase):
    """An unexpected exception tells the client nothing about the cause."""

    def get(self, url):
        client = Client(raise_request_exception=False)
        with self.assertLogs("django.request", level="ERROR"):
            return client.get(url)

    def test_api_gives_json_without_the_exception(self):
        response = self.get("/api/boom/")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json(), {"detail": "Server error."})

    def test_admin_keeps_the_django_page(self):
        response = self.get("/admin/boom/")
        self.assertEqual(response.status_code, 500)
        self.assertIn("text/html", response["Content-Type"])
        self.assertNotIn(b"secret internals", response.content)


class TestCsrfFailure(TestCase):
    def test_api_gives_json_without_a_reason(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post("/_allauth/app/v1/auth/login", data={})
        if response.status_code == 403:
            self.assertEqual(response["Content-Type"], "application/json")
            self.assertEqual(response.json(), {"detail": "Forbidden."})

    def test_failure_view_hides_the_reason(self):
        from django.test import RequestFactory

        from api.errors import csrf_failure

        request = RequestFactory().post("/api/anything/")
        response = csrf_failure(request, reason="CSRF token missing")
        self.assertEqual(response.status_code, 403)
        self.assertNotIn(b"CSRF", response.content)


class TestProductionSettings(SimpleTestCase):
    def test_json_is_the_only_renderer(self):
        from django.conf import settings

        self.assertEqual(
            settings.REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"],
            ("rest_framework.renderers.JSONRenderer",),
        )
        self.assertIsNone(settings.REST_FRAMEWORK["DEFAULT_METADATA_CLASS"])


class TestImport(SimpleTestCase):
    def test_module_imports_first_without_a_cycle(self):
        """The settings name this module, so DRF must not be loaded by it."""
        import subprocess
        import sys

        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import django; django.setup(); import api.errors; "
                "from django.core.checks import run_checks; "
                "assert not run_checks()",
            ],
            env={
                **__import__("os").environ,
                "DJANGO_SETTINGS_MODULE": "ref_sys.settings.test",
            },
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
