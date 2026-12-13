from django.test import TestCase

import audit
from accounts import deletion
from audit.models import LogEntry
from helper.models import Address
from helper.models import Location
from ref_sys.tests.factories import make_user


def entries(**filters):
    return LogEntry.objects.filter(**filters).order_by("id")


class LocationLogTests(TestCase):
    def setUp(self):
        self.staff = make_user("staff", is_staff=True)

    def test_location_and_its_address(self):
        with audit.scope(actor=self.staff):
            address = Address.objects.create(street="Main", city="Bern")
            location = Location.objects.create(name="Dojo", address=address)
            location.name = "Big Dojo"
            location.save()
            address.city = "Thun"
            address.save()
        names = [(e.target_type.model, e.action) for e in entries(actor=self.staff)]
        self.assertEqual(
            names,
            [
                ("address", "created"),
                ("location", "created"),
                ("location", "updated"),
                ("address", "updated"),
            ],
        )
        # The address change shows on the location that uses it.
        change = entries(target_type__model="address", action="updated").get()
        self.assertEqual(change.related_type.model, "location")
        self.assertEqual(change.related_id, str(location.pk))
        self.assertEqual(
            [(c["field"], c["old"], c["new"]) for c in change.changes],
            [("city", "Bern", "Thun")],
        )

    def test_location_address_is_logged_with_its_name(self):
        address = Address.objects.create(street="Main", city="Bern")
        Location.objects.create(name="Dojo", address=address)
        change = next(
            c
            for c in entries(target_type__model="location").get().changes
            if c["field"] == "address"
        )
        self.assertEqual(change["new"], {"pk": address.pk, "repr": str(address)})

    def test_deleting_a_location_is_logged(self):
        location = Location.objects.create(name="Dojo")
        location.delete()
        self.assertEqual(
            [e.action for e in entries(target_type__model="location")],
            ["created", "deleted"],
        )


class PersonalAddressTests(TestCase):
    def test_personal_address_shows_on_the_referee(self):
        referee = make_user("anna").referee
        address = Address.objects.create(street="Secret Street", city="Bern")
        referee.address = address
        referee.save()
        address.city = "Thun"
        address.save()
        entry = entries(target_type__model="address", action="updated").get()
        self.assertEqual(entry.related_type.model, "referee")
        self.assertEqual(entry.related_id, str(referee.pk))

    def test_an_unused_address_takes_its_log_with_it(self):
        referee = make_user("anna").referee
        old = Address.objects.create(street="Old Street", city="Bern")
        referee.address = old
        referee.save()
        new = Address.objects.create(street="New Street", city="Thun")
        referee.address = new
        referee.save()  # the old address is deleted: nothing uses it
        self.assertFalse(Address.objects.filter(pk=old.pk).exists())
        self.assertFalse(
            entries(target_id=str(old.pk), target_type__model="address").exists()
        )

    def test_anonymising_removes_the_personal_address_from_the_log(self):
        staff = make_user("staff", is_staff=True)
        user = make_user("anna", first_name="Anna")
        address = Address.objects.create(street="Secret Street", city="Bern")
        with audit.scope(actor=staff):
            user.referee.address = address
            user.referee.save()
            address.city = "Thun"
            address.save()
        deletion.delete_account(user, by=staff, notify=False)
        deletion.anonymise(user)
        dump = " ".join(str(e.changes) + e.target_repr for e in LogEntry.objects.all())
        self.assertNotIn("Secret", dump)
        self.assertNotIn("Thun", dump)
        self.assertFalse(Address.objects.filter(pk=address.pk).exists())
