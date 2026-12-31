"""
What the imprint and privacy page needs to know about this installation.

The operator sets it in the environment (see ref_sys.settings.base), so the
published images hold no details of any organisation.
"""

from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from shop.operator import shop_organisation


class LegalNoticeView(APIView):
    """
    GET: the operator of this installation, where the data is stored and
    where the source code is. Public: the page is read before registering.
    """

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        """Give the operator's details; values not set are empty."""
        return Response(
            {
                "organisation": {
                    "name": settings.ORGANISATION_NAME,
                    "address": settings.ORGANISATION_ADDRESS,
                    "email": settings.ORGANISATION_EMAIL,
                },
                # None unless the shop has its own details.
                "shop_organisation": shop_organisation(),
                "data_location": settings.DATA_LOCATION,
                "source_code_url": settings.SOURCE_CODE_URL,
            }
        )
