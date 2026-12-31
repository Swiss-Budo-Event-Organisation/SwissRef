from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase


class LegalNoticeTests(APITestCase):
    @override_settings(
        ORGANISATION_NAME="Example Association",
        ORGANISATION_ADDRESS="Street 1\n3000 Bern",
        ORGANISATION_EMAIL="office@example.org",
        DATA_LOCATION="Switzerland",
        SOURCE_CODE_URL="https://example.org/source",
    )
    def test_anyone_reads_the_operators_details(self) -> None:
        response = self.client.get(reverse("legal"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "organisation": {
                    "name": "Example Association",
                    "address": "Street 1\n3000 Bern",
                    "email": "office@example.org",
                },
                "shop_organisation": None,
                "data_location": "Switzerland",
                "source_code_url": "https://example.org/source",
            },
        )

    @override_settings(
        SHOP_ORGANISATION_NAME="Example Shop",
        SHOP_ORGANISATION_UID="CHE-000.000.000",
    )
    def test_the_shop_can_have_its_own_organisation(self) -> None:
        response = self.client.get(reverse("legal"))

        self.assertEqual(
            response.json()["shop_organisation"],
            {
                "name": "Example Shop",
                "address": "",
                "email": "",
                "phone": "",
                "website": "",
                "uid": "CHE-000.000.000",
            },
        )

    def test_a_stale_token_does_not_keep_the_page_from_loading(self) -> None:
        self.client.credentials(HTTP_AUTHORIZATION="Bearer expired")

        self.assertEqual(self.client.get(reverse("legal")).status_code, 200)

    def test_only_reading_is_allowed(self) -> None:
        self.assertEqual(self.client.post(reverse("legal")).status_code, 405)
