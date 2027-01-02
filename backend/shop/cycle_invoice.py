"""
The API of Cycle Invoice, the invoicing tool, as far as the shop uses it (see
shop.tasks for the order of the calls). Without a login nothing is
called, and invoices are made by hand (see shop.invoicing).

The tool describes its API as OpenAPI (`api/schema/`, for signed-in users) and
has no test system. The schema leaves these open, so they are as its operator
described them or assumed:

* it lists an invoice's `items` as read-only; items are added with a PATCH of
  the invoice all the same, which may add to its lines or replace them (see
  shop.tasks),
* it does not describe those entries: they have the fields of a document item,
  with an `id`,
* it gives no body for `send-email` (`subject` and `message`) and
  `cancel-by-reversal` (`date`), and no values for an invoice's `status`,
  of which only `draft` is relied on.

Errors say what failed and with which status, never what was sent or answered.
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import parse_qs
from urllib.parse import urlsplit

import requests
from django.conf import settings

from shop import cycle_login

logger = logging.getLogger(__name__)

#: Seconds the tool has to answer.
TIMEOUT = 15

#: How many pages of a search are read.
MAX_PAGES = 10

CONTACTS = "api/party/contact/"
INVOICES = "api/sale/invoice/"
LINES = "api/sale/document-item/"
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


class LoginRejected(CycleInvoiceError):
    """The username and password are not accepted."""

    code = "login"


def connected() -> bool:
    """Tell whether a login is configured."""
    return bool(settings.CYCLE_INVOICE_USERNAME and settings.CYCLE_INVOICE_PASSWORD)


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
        LoginRejected: If signing in does not work.
    """
    changes = method != "GET"
    lost = Unknown if changes else Unreachable

    def call(access: str) -> requests.Response:
        try:
            return requests.request(
                method,
                f"{settings.CYCLE_INVOICE_URL.rstrip('/')}/{path}",
                cookies={cycle_login.ACCESS_COOKIE: access},
                timeout=TIMEOUT,
                # A redirect could take the token somewhere else.
                allow_redirects=False,
                **kwargs,
            )
        except requests.ConnectTimeout as error:
            raise Unreachable("No connection") from error
        except requests.RequestException as error:
            raise lost(type(error).__name__) from error

    access = cycle_login.tokens()[0] or cycle_login.renew("")
    response = call(access)
    # Nothing was done, so it is safe to call again with a new token.
    if response.status_code == 401:
        response = call(cycle_login.renew(access))
        if response.status_code == 401:
            raise Refused("HTTP 401")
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


def contacts_named(term: str) -> list[dict]:
    """Search the contacts by last name.

    Args:
        term: What their last name contains.

    Returns:
        The first contacts found.
    """
    params = {"limit": 20, "last_name__icontains": term}
    return request("GET", CONTACTS, params=params)["results"]
