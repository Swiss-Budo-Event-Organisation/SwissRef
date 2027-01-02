"""A stand-in for Cycle Invoice, as far as the shop uses it (see cycle_invoice)."""

import json
import uuid
from decimal import Decimal
from unittest import mock

import requests


class FakeCycleInvoice:
    def __init__(self):
        self.contacts = {}
        self.invoices = {}
        self.products = {}
        self.calls = []
        self.mails = []
        # Whether a PATCH replaces the lines of an invoice or adds to them.
        self.replaces = False
        # The login: the password and the tokens that work.
        self.password = "secret"
        self.access = self.refresh = None
        self.logins = self.refreshed = self.issued = 0
        # Whether the account uses two-factor authentication.
        self.mfa = False
        # Whether a refresh gives a new refresh token too.
        self.rotate = False
        # (method, part of the path): a status or an exception to answer with.
        self.failures = {}

    def patch(self):
        return mock.patch("shop.cycle_invoice.requests.request", self.request)

    def add_product(self, name="D - Headset", account="account-sell"):
        key = str(uuid.uuid4())
        self.products[key] = {
            "id": key,
            "name": name,
            "description": "From the tool",
            "account_sell": account,
            "price": "20.00",
        }
        return key

    def add_contact(self, first_name, last_name, email):
        key = str(uuid.uuid4())
        self.contacts[key] = {
            "id": key,
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
        }
        return key

    def count(self, method, part=""):
        return sum(1 for m, path, _b in self.calls if m == method and part in path)

    def body(self, method, part):
        return next(b for m, path, b in self.calls if m == method and part in path)

    def request(self, method, url, params=None, json=None, **kwargs):
        path = url.split("//", 1)[1].split("/", 1)[1]
        self.calls.append((method, path, json))
        cookies = kwargs.get("cookies", {})
        if path == "api/auth/login/":
            self.logins += 1
            if json["password"] != self.password:
                return self.answer(400)
            if self.mfa:
                challenge = {"ephemeral_token": "x", "method": "app"}
                return self.answer(200, {**challenge, "mfa_enabled": True})
            return self.tokens(login=True)
        if path == "api/auth/token/refresh/":
            if cookies.get("auth-refresh-jwt") != self.refresh:
                return self.answer(401)
            self.refreshed += 1
            return self.tokens(refresh=self.rotate)
        if cookies.get("auth-jwt") != self.access:
            return self.answer(401)
        for (failing, part), failure in self.failures.items():
            if failing == method and part in path:
                if isinstance(failure, int):
                    return self.answer(failure)
                raise failure
        kind, _, rest = path.removeprefix("api/").partition("/")
        _name, _, rest = rest.partition("/")
        key, _, action = rest.strip("/").partition("/")
        if path.startswith("api/sale/document-item/"):
            return self.line(method, key, json)
        if kind == "party":
            return self.contact(method, key, params, json)
        if kind == "product":
            if key:
                return self.answer(200, self.products[key])
            found = [
                p
                for p in self.products.values()
                if params["search"].lower() in p["name"].lower()
            ]
            return self.answer(200, {"results": found, "next": None})
        return self.invoice(method, key, action, json)

    def line(self, method, key, changes):
        for invoice in self.invoices.values():
            for item in invoice["items"]:
                if item["id"] != key:
                    continue
                if method == "DELETE":
                    invoice["items"].remove(item)
                    self.total(invoice)
                    return self.answer(204)
                item.update(changes)
                self.total(invoice)
                return self.answer(200, item)
        return self.answer(404)

    def tokens(self, refresh=True, login=False):
        self.issued += 1
        self.access = f"access-{self.issued}"
        if refresh:
            self.refresh = f"refresh-{self.issued}"
        # Without a new refresh token the field is there, but empty.
        body = {
            "access": self.access,
            "refresh": self.refresh if refresh else "",
            "access_expiration": "2027-01-02T10:05:00Z",
            "refresh_expiration": "2027-01-09T10:00:00Z",
        }
        if login:
            body |= {"mfa_enabled": False, "user": {}}
        response = self.answer(200, body)
        response.cookies.set("auth-jwt", self.access)
        if refresh:
            response.cookies.set("auth-refresh-jwt", self.refresh)
        return response

    def total(self, invoice):
        amounts = (
            Decimal(item["quantity"]) * Decimal(item["price"])
            for item in invoice["items"]
        )
        invoice["total_sum"] = str(sum(amounts, Decimal(0)))

    def contact(self, method, key, params, body):
        if method == "POST":
            # The lengths the tool takes.
            limits = {"number": 10, "zip_code": 12}
            if any(len(body[name]) > limit for name, limit in limits.items()):
                return self.answer(400)
            key = str(uuid.uuid4())
            self.contacts[key] = {**body, "id": key}
            return self.answer(201, self.contacts[key])
        if key:
            found = self.contacts.get(key)
            return self.answer(200 if found else 404, found)
        results = [
            contact
            for contact in self.contacts.values()
            if all(
                value.lower() in contact[name.removesuffix("__icontains")].lower()
                for name, value in params.items()
                if name != "limit"
            )
        ]
        return self.answer(200, {"results": results, "next": None})

    def invoice(self, method, key, action, body):
        if method == "POST" and not key:
            key = str(uuid.uuid4())
            number = f"INV-{len(self.invoices) + 1}"
            self.invoices[key] = {
                **body,
                "id": key,
                "document_number": number,
                "status": "draft",
                "cancelled_date": None,
                "paid_sum": "0",
                "total_sum": "0",
            }
            return self.answer(201, self.invoices[key])
        if key not in self.invoices:
            return self.answer(404)
        invoice = self.invoices[key]
        if method == "PATCH":
            old = [] if self.replaces else invoice["items"]
            new = [
                {**item, "id": str(uuid.uuid4()), "document": key}
                for item in body["items"]
            ]
            invoice.update(body, items=old + new)
            self.total(invoice)
        elif method == "DELETE":
            del self.invoices[key]
            return self.answer(204)
        elif action == "reset-to-draft":
            invoice["status"] = "draft"
        elif action == "finish":
            invoice["status"] = "open"
        elif action == "send-email":
            self.mails.append(body)
        elif action == "cancel-by-reversal":
            invoice["cancelled_date"] = body["date"]
        return self.answer(200, invoice)

    def answer(self, status, data=None):
        response = requests.Response()
        response.status_code = status
        response._content = b"" if data is None else json.dumps(data).encode()
        return response
