from unittest import skipUnless

from django.contrib.auth.models import User
from django.db import InternalError
from django.db import connection
from django.db import transaction
from django.test import TestCase
from django.test import TransactionTestCase
from rest_framework.test import APIClient

import audit
from audit import registry
from audit.models import ImmutableError
from audit.models import LogEntry
from helper.models import Address
from helper.models import Location
from ref_sys import urls as root_urls
from ref_sys.tests.factories import make_user


class AuditTestCase(TestCase):
    """Audits Location (parent: its address) and Address for the tests."""

    def setUp(self):
        saved = dict(registry._registry)
        self.addCleanup(registry._registry.update, saved)
        self.addCleanup(registry._registry.clear)
        registry.clear()
        registry.register(Address)
        registry.register(Location, related="address")
        self.user = make_user("staff", is_staff=True)

    def entries(self, **filters):
        return LogEntry.objects.filter(**filters).order_by("id")


class RecordingTests(AuditTestCase):
    def test_create_update_delete(self):
        with audit.scope(actor=self.user, source="api"):
            location = Location.objects.create(name="Dojo", description="Main")
            location.name = "Big Dojo"
            location.save()
            pk = location.pk
            location.delete()
        created, updated, deleted = self.entries()
        self.assertEqual(created.action, "created")
        self.assertEqual(created.target_repr, "Dojo")
        self.assertEqual(updated.action, "updated")
        self.assertEqual(
            [(c["field"], c["old"], c["new"]) for c in updated.changes],
            [("name", "Dojo", "Big Dojo")],
        )
        self.assertEqual(deleted.action, "deleted")
        self.assertEqual(deleted.target_id, str(pk))
        self.assertEqual(deleted.changes[0]["new"], None)
        for entry in (created, updated, deleted):
            self.assertEqual(entry.actor, self.user)
            self.assertEqual(entry.source, "api")
        self.assertEqual(len({e.batch_id for e in self.entries()}), 1)

    def test_no_entry_without_change(self):
        location = Location.objects.create(name="Dojo")
        location.save()
        self.assertEqual(self.entries().count(), 1)

    def test_update_fields_limits_the_comparison(self):
        location = Location.objects.create(name="Dojo")
        location.name = "Other"
        location.description = "Changed"
        location.save(update_fields=["name"])
        fields = [c["field"] for c in self.entries().last().changes]
        self.assertEqual(fields, ["name"])

    def test_foreign_key_keeps_pk_and_name(self):
        address = Address.objects.create(street="Main", city="Bern")
        Location.objects.create(name="Dojo", address=address)
        change = next(
            c
            for c in self.entries(target_repr="Dojo").get().changes
            if c["field"] == "address"
        )
        self.assertEqual(change["new"], {"pk": address.pk, "repr": str(address)})

    def test_parent_is_recorded(self):
        address = Address.objects.create(street="Main", city="Bern")
        Location.objects.create(name="Dojo", address=address)
        entry = self.entries().last()
        self.assertEqual(entry.related_id, str(address.pk))

    def test_system_without_request(self):
        Location.objects.create(name="Dojo")
        entry = self.entries().get()
        self.assertIsNone(entry.actor)
        self.assertEqual(entry.source, "system")

    def test_suppressed(self):
        with audit.suppressed():
            Location.objects.create(name="Dojo")
        self.assertFalse(self.entries().exists())

    def test_unaudited_model_is_ignored(self):
        make_user("someone")
        self.assertFalse(self.entries().exists())

    def test_excluded_fields_are_not_logged(self):
        registry.register(User, exclude=["email"])
        user = User.objects.create_user("x", "x@example.com", "pw-123456789")
        names = [c["field"] for c in self.entries(target_id=user.pk).get().changes]
        self.assertNotIn("password", names)
        self.assertNotIn("last_login", names)
        self.assertNotIn("email", names)
        self.assertIn("username", names)

    def test_classification_hook(self):
        registry.register(
            Location,
            action=lambda old, new, created: (
                "archived" if new.get("name") == "Old" else None
            ),
        )
        location = Location.objects.create(name="Dojo")
        location.name = "Old"
        location.save()
        self.assertEqual(self.entries().last().action, "archived")


class BulkTests(AuditTestCase):
    def test_bulk_update_logs_each_changed_object(self):
        a = Location.objects.create(name="A")
        b = Location.objects.create(name="B", description="x")
        LogEntry.objects.all()  # warm
        before = self.entries().count()
        audit.bulk_update(Location.objects.all(), description="x")
        new = list(self.entries()[before:])
        self.assertEqual([e.target_id for e in new], [str(a.pk)])
        self.assertEqual(new[0].changes[0]["new"], "x")
        self.assertEqual(Location.objects.get(pk=b.pk).description, "x")

    def test_bulk_create(self):
        audit.bulk_create(Location, [Location(name="A"), Location(name="B")])
        self.assertEqual(self.entries(action="created").count(), 2)


class AtomicityTests(TransactionTestCase):
    # Keeps the data the migrations create for later tests.
    serialized_rollback = True

    def test_rollback_leaves_no_entry(self):
        saved = dict(registry._registry)
        self.addCleanup(registry._registry.update, saved)
        self.addCleanup(registry._registry.clear)
        registry.clear()
        registry.register(Location)
        try:
            with transaction.atomic():
                Location.objects.create(name="Dojo")
                raise RuntimeError
        except RuntimeError:
            pass
        self.assertFalse(Location.objects.exists())
        self.assertFalse(LogEntry.objects.exists())


class ImmutabilityTests(AuditTestCase):
    def setUp(self):
        super().setUp()
        Location.objects.create(name="Dojo")
        self.entry = self.entries().get()

    def test_save_is_refused(self):
        self.entry.target_repr = "x"
        with self.assertRaises(ImmutableError):
            self.entry.save()

    def test_delete_is_refused(self):
        with self.assertRaises(ImmutableError):
            self.entry.delete()
        with self.assertRaises(ImmutableError):
            LogEntry.objects.all().delete()
        with self.assertRaises(ImmutableError):
            LogEntry.objects.update(target_repr="x")


class PurgeTests(AuditTestCase):
    def test_purge_on_delete(self):
        registry.register(Location, purge_on_delete=True)
        location = Location.objects.create(name="Dojo")
        self.assertEqual(self.entries().count(), 1)
        location.delete()
        self.assertFalse(self.entries().exists())

    def test_purge_removes_entries_and_keeps_one_marker(self):
        address = Address.objects.create(street="Main", city="Bern")
        Location.objects.create(name="Dojo", address=address)
        other = Location.objects.create(name="Other")
        self.assertEqual(self.entries().count(), 3)
        registry.register(User)
        with audit.scope(actor=self.user):
            Location.objects.create(name="By staff")
        before = self.entries(actor=self.user).count()
        removed = audit.purge(address)
        self.assertEqual(removed, 2)  # the address and the location naming it
        audit.record_anonymised(address, "Anonymised after deletion")
        marker = self.entries(action="anonymised").get()
        self.assertEqual(marker.changes[0]["label"], "Anonymised after deletion")
        self.assertEqual(marker.target_repr, "Deleted user")
        self.assertTrue(self.entries(target_id=other.pk).exists())
        self.assertEqual(self.entries(actor=self.user).count(), before)

    def test_purged_user_loses_name_on_their_entries(self):
        with audit.scope(actor=self.user):
            Location.objects.create(name="By staff")
        audit.purge(self.user)
        entry = self.entries().get()
        self.assertIsNone(entry.actor)
        self.assertEqual(entry.actor_repr, "Deleted user")


class ApiTests(AuditTestCase):
    url = "/api/log/"

    def setUp(self):
        super().setUp()
        self.client = APIClient()

    def test_staff_only(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.client.force_authenticate(make_user("plain"))
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_actor_comes_from_the_api_user(self):
        # Changes made in a request are attributed to its (DRF) user.
        from django.test import override_settings
        from django.urls import path
        from rest_framework.decorators import api_view
        from rest_framework.response import Response

        @api_view(["POST"])
        def make(request):
            Location.objects.create(name="Via API")
            return Response()

        urls = type(
            "U", (), {"urlpatterns": [*root_urls.urlpatterns, path("make/", make)]}
        )
        with override_settings(ROOT_URLCONF=urls):
            self.client.force_authenticate(self.user)
            self.client.post("/make/")
        entry = self.entries().get()
        self.assertEqual(entry.actor, self.user)
        self.assertEqual(entry.source, "api")

    def test_list_filters_and_paging(self):
        address = Address.objects.create(street="Main", city="Bern")
        for i in range(25):
            Location.objects.create(name=f"L{i}", address=address)
        self.client.force_authenticate(self.user)
        first = self.client.get(self.url).json()
        self.assertEqual(len(first["results"]), 20)
        second = self.client.get(
            self.url, {"before": first["next_before"], "limit": 100}
        ).json()
        self.assertEqual(len(second["results"]), 6)
        self.assertIsNone(second["next_before"])
        by_parent = self.client.get(
            self.url, {"target": f"helper.address:{address.pk}", "limit": 100}
        ).json()
        self.assertEqual(len(by_parent["results"]), 26)
        only_locations = self.client.get(
            self.url, {"type": "helper.location", "limit": 100}
        ).json()
        self.assertEqual(len(only_locations["results"]), 25)
        none = self.client.get(self.url, {"action": "deleted"}).json()
        self.assertEqual(none["results"], [])
        field = self.client.get(self.url, {"field": "street"}).json()
        self.assertEqual(len(field["results"]), 1)

    def test_bad_filters(self):
        self.client.force_authenticate(self.user)
        for params in (
            {"target": "nope"},
            {"limit": "0"},
            {"before": "x"},
            {"since": "never"},
        ):
            self.assertEqual(self.client.get(self.url, params).status_code, 400, params)

    def test_values_are_translated_for_choices(self):
        self.client.force_authenticate(self.user)
        Location.objects.create(name="A")
        entry = self.client.get(self.url).json()["results"][0]
        self.assertEqual(entry["action_display"], "Created")
        self.assertEqual(entry["actor"], None)


class TaskTests(AuditTestCase):
    def test_task_changes_are_the_systems(self):
        from audit import tasks

        class T:
            name = "example.task"

        tasks._start(task_id="1", task=T())
        try:
            Location.objects.create(name="By task")
        finally:
            tasks._stop(task_id="1")
        entry = self.entries().get()
        self.assertEqual(
            (entry.source, entry.task, entry.actor), ("task", "example.task", None)
        )
        Location.objects.create(name="After")
        self.assertEqual(self.entries().last().source, "system")


@skipUnless(connection.vendor == "postgresql", "the trigger exists on PostgreSQL only")
class TriggerTests(AuditTestCase):
    """The database refuses what the model refuses, even for raw SQL."""

    def setUp(self):
        super().setUp()
        with audit.scope(actor=self.user):
            Location.objects.create(name="Dojo")
        self.entry = self.entries().get()

    def test_raw_update_and_delete_are_refused(self):
        for sql in (
            "UPDATE audit_logentry SET target_repr = 'x'",
            "DELETE FROM audit_logentry",
        ):
            with self.assertRaises(InternalError), transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(sql)
        self.assertEqual(self.entries().get().target_repr, "Dojo")

    def test_deleting_the_actor_still_works(self):
        self.user.delete()
        entry = self.entries().get()
        self.assertIsNone(entry.actor_id)
        self.assertEqual(entry.target_repr, "Dojo")

    def test_purge_still_works(self):
        audit.purge(self.user)
        self.assertEqual(self.entries().get().actor_repr, "Deleted user")
        self.assertEqual(
            audit.purge(
                self.entry.target_type.get_object_for_this_type(pk=self.entry.target_id)
            ),
            1,
        )


class ValueTests(TestCase):
    def test_decimals_compare_by_value(self):
        from decimal import Decimal

        from audit.values import serialise
        from competition.models import Grade

        field = Grade._meta.get_field("grade")
        self.assertEqual(serialise(field, Decimal("9")), "9.00")
        self.assertEqual(serialise(field, Decimal("9.00")), "9.00")
        self.assertEqual(serialise(field, Decimal("8.5")), "8.50")


class SerializerTests(AuditTestCase):
    def test_target_has_a_label(self):
        Location.objects.create(name="Dojo")
        client = APIClient()
        client.force_authenticate(self.user)
        entry = client.get("/api/log/").json()["results"][0]
        self.assertEqual(entry["target"]["label"], "Location")
        self.assertEqual(entry["target"]["type"], "helper.location")

    def test_type_label_keeps_the_case_of_german_nouns(self):
        from django.contrib.contenttypes.models import ContentType
        from django.utils import translation

        from audit.serializers import _type_label
        from competition.models import InvitedReferee

        ctype = ContentType.objects.get_for_model(InvitedReferee)
        with translation.override("de"):
            self.assertEqual(_type_label(ctype), "Aufgebotener Kampfrichter")
