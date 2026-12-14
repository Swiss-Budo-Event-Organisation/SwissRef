"""The layout of the admin's sign-in pages follows the look of the app."""

from django.test import TestCase


class EntranceLayoutTest(TestCase):
    def test_sign_in_uses_the_app_layout(self):
        response = self.client.get("/admin/sign-in/")
        self.assertContains(response, "accounts/entrance.css")
        self.assertContains(response, "accounts/logo-stacked.svg")
        self.assertContains(response, 'alt="SwissRef"')
        self.assertNotContains(response, "Menu:")
