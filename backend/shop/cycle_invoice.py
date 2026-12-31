"""
The API of Cycle Invoice, the invoicing tool, as far as the shop uses it (see
shop.tasks for the order of the calls). Without CYCLE_INVOICE_TOKEN nothing is
called, and invoices are made by hand (see shop.invoicing).

The tool has no public documentation and no test system. The paths and bodies
are as its operator described them. Assumed, not confirmed:

* the token is sent as `Authorization: Token <token>`,
* a product can be read by its id, as a contact and an invoice can,
* contacts can be filtered with `email__icontains`,
* `finish` is called with POST, and items are added with PATCH.

Errors say what failed and with which status, never what was sent or answered.
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import parse_qs
from urllib.parse import urlsplit

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

#: Seconds the tool has to answer.
TIMEOUT = 15

#: How many pages of a search are read.
MAX_PAGES = 10

CONTACTS = "api/party/contact/"
INVOICES = "api/sale/invoice/"
PRODUCTS = "api/product/product/"


class CycleInvoiceError(Exception):
    """A call failed. `code` says how, for the users."""

    code = "refused"


class Refused(CycleInvoiceError):
    """The tool did not accept the call; a person has to look at it."""


class Unreachable(CycleInvoiceError):
    """Nothing was done, so trying again later can help."""

    code = "unreachable"


class Unknown(CycleInvoiceError):
    """The answer was lost: the call may or may not have been carried out."""

    code = "unknown"


def connected() -> bool:
    """Tell whether a token is configured."""
    return bool(settings.CYCLE_INVOICE_TOKEN)


def request(method: str, path: str, **kwargs: Any) -> Any:
    """Call the tool.

    Args:
        method: The HTTP method.
        path: The path below the address of the tool.
        **kwargs: The `params` or `json` of the request.

    Returns:
        The decoded answer, or None if it has no body.

    Raises:
        Unreachable: If nothing reached the tool, or it did nothing.
        Unknown: If a change may have been made, but that is not certain.
        Refused: If the tool did not accept the call.
    """
    changes = method != "GET"
    lost = Unknown if changes else Unreachable
    try:
        response = requests.request(
            method,
            f"{settings.CYCLE_INVOICE_URL.rstrip('/')}/{path}",
            headers={"Authorization": f"Token {settings.CYCLE_INVOICE_TOKEN}"},
            timeout=TIMEOUT,
            # A redirect could take the token somewhere else.
            allow_redirects=False,
            **kwargs,
        )
    except requests.ConnectTimeout as error:
        raise Unreachable("No connection") from error
    except requests.RequestException as error:
        raise lost(type(error).__name__) from error
    status = response.status_code
    if status == 429:
        raise Unreachable(f"HTTP {status}")
    if status >= 500:
        raise lost(f"HTTP {status}")
    if status >= 300:
        raise Refused(f"HTTP {status}")
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        # A finished or sent invoice need not answer with data.
        if changes:
            return None
        raise Refused("Not JSON") from None


def search(path: str, params: dict) -> list[dict]:
    """Give all results of a search.

    Args:
        path: The path of the list.
        params: The filters.

    Returns:
        The results of the first MAX_PAGES pages.
    """
    results: list[dict] = []
    for _page in range(MAX_PAGES):
        answer = request("GET", path, params=params)
        results += answer["results"]
        if not answer.get("next"):
            return results
        # Only the parameters are taken: the token goes to no other address.
        params = parse_qs(urlsplit(answer["next"]).query)
    raise Refused("Too many results")


def products(term: str) -> list[dict]:
    """Search the products.

    Args:
        term: What their name contains.

    Returns:
        The first products by name.
    """
    params = {"limit": 20, "search": term, "ordering": "name"}
    return request("GET", PRODUCTS, params=params)["results"]
