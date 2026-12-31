"""A stand-in for Cycle Invoice, as far as the shop uses it (see cycle_invoice)."""

import json
import uuid
from unittest import mock

import requests


class FakeCycleInvoice:
    def __init__(self):
        self.contacts = {}
        self.invoices = {}
        self.products = {}
        self.calls = []
        self.mails = []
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
        for (failing, part), failure in self.failures.items():
            if failing == method and part in path:
                if isinstance(failure, int):
                    return self.answer(failure)
                raise failure
        kind, _, rest = path.removeprefix("api/").partition("/")
        _name, _, rest = rest.partition("/")
        key, _, action = rest.strip("/").partition("/")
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

    def contact(self, method, key, params, body):
        if method == "POST":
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
            }
            return self.answer(201, self.invoices[key])
        invoice = self.invoices[key]
        if method == "PATCH":
            invoice.update(body)
        elif method == "DELETE":
            del self.invoices[key]
            return self.answer(204)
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
