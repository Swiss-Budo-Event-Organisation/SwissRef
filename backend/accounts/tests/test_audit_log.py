from datetime import timedelta

from django.contrib.auth.models import Group
from django.test import TestCase
from django.utils import timezone

import audit
from accounts import deletion
from accounts.tasks import delete_expired_email_changes
from accounts.tasks import delete_expired_registrations
from audit.models import LogEntry
from ref_sys.tests.factories import make_user


def entries(**filters):
    return LogEntry.objects.filter(**filters).order_by("id")


class UserLogTests(TestCase):
    def setUp(self):
        self.staff = make_user("staff", is_staff=True)
        self.before = LogEntry.objects.count()

    def new(self):
        return LogEntry.objects.order_by("id")[self.before :]

    def test_creating_a_user_logs_user_referee_and_account(self):
        with audit.scope(actor=self.staff):
            user = make_user("anna", first_name="Anna", email="anna@example.com")
        kinds = {(e.target_type.model, e.action) for e in self.new()}
        self.assertIn(("user", "created"), kinds)
        self.assertIn(("referee", "created"), kinds)
        self.assertIn(("account", "created"), kinds)
        for e in LogEntry.objects.filter(
            target_id=str(user.pk), target_type__model="user"
        ):
            fields = [c["field"] for c in e.changes]
            self.assertIn("email", fields)  # personal data is kept
            self.assertNotIn("password", fields)
            self.assertNotIn("date_joined", fields)

    def test_entries_of_referee_and_account_show_on_the_user(self):
        user = make_user("anna")
        for kind in ("referee", "account"):
            entry = entries(target_type__model=kind, related_id=str(user.pk)).get()
            self.assertEqual(entry.related_type.model, "user")

    def test_update_logs_old_and_new(self):
        user = make_user("anna")
        with audit.scope(actor=self.staff):
            user.last_name = "Muster"
            user.save()
        entry = entries(target_type__model="user", action="updated").get()
        self.assertEqual(
            [(c["field"], c["old"], c["new"]) for c in entry.changes],
            [("last_name", "", "Muster")],
        )
        self.assertEqual(entry.actor, self.staff)

    def test_login_is_not_logged(self):
        user = make_user("anna")
        count = LogEntry.objects.count()
        from django.contrib.auth import signals  # noqa: F401
        from django.contrib.auth.models import update_last_login  # noqa: F401

        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        self.assertEqual(LogEntry.objects.count(), count)

    def test_groups_are_logged(self):
        user = make_user("anna")
        group = Group.objects.create(name="Testers")
        user.groups.add(group)
        entry = entries(target_type__model="user", action="updated").last()
        self.assertEqual(entry.changes[0]["field"], "groups")
        self.assertEqual(entry.changes[0]["added"], ["Testers"])

    def test_deleting_and_restoring_an_account(self):
        user = make_user("anna")
        deletion.delete_account(user, by=self.staff, notify=False)
        deleted = entries(target_type__model="account", action="deleted")
        self.assertEqual(deleted.count(), 1)
        deletion.restore_account(user)
        self.assertEqual(
            entries(target_type__model="account", action="restored").count(), 1
        )

    def test_expired_email_changes_are_logged_per_account(self):
        user = make_user("anna")
        account = user.account
        account.pending_email = "new@example.com"
        account.pending_email_sent = timezone.now() - timedelta(days=30)
        account.save()
        count = LogEntry.objects.count()
        self.assertEqual(delete_expired_email_changes(), 1)
        entry = LogEntry.objects.order_by("id")[count:].get()
        self.assertEqual(entry.source, "system")
        self.assertEqual(
            [(c["field"], c["old"], c["new"]) for c in entry.changes],
            [("pending_email", "new@example.com", "")],
        )


class AnonymisingTests(TestCase):
    def test_anonymising_leaves_one_entry_without_details(self):
        staff = make_user("staff", is_staff=True)
        user = make_user(
            "anna", first_name="Anna", last_name="Muster", email="a@example.com"
        )
        with audit.scope(actor=staff):
            user.first_name = "Anne"
            user.save()
            user.referee.phone = "+41 79 000 00 00"
            user.referee.save()
        # What the user did stays, without their name.
        with audit.scope(actor=user):
            staff.first_name = "Boss"
            staff.save()
        deletion.delete_account(user, by=staff, notify=False)
        deletion.anonymise(user)
        user.refresh_from_db()

        about = entries(target_id=str(user.pk), target_type__model="user")
        self.assertEqual([e.action for e in about], ["anonymised"])
        marker = about.get()
        self.assertEqual(marker.target_repr, "Deleted user")
        self.assertEqual(marker.changes[0]["label"], "Anonymised after deletion")
        self.assertFalse(
            entries(target_type__model__in=["referee", "account"])
            .exclude(related_id=str(staff.pk))
            .exists()
        )
        dump = " ".join(
            str(e.changes) + e.target_repr + e.actor_repr
            for e in LogEntry.objects.all()
        )
        for secret in ("Anna", "Anne", "Muster", "a@example.com", "79 000"):
            self.assertNotIn(secret, dump)
        boss = entries(target_id=str(staff.pk), target_type__model="user").last()
        self.assertEqual(boss.actor_repr, "Deleted user")
        self.assertIsNone(boss.actor)


class RegistrationTests(TestCase):
    def test_expired_registrations_leave_nothing_in_the_log(self):
        from datetime import timedelta

        from django.contrib.auth.models import User

        user = make_user("spam", email="spam@example.com", is_active=False)
        User.objects.filter(pk=user.pk).update(
            date_joined=timezone.now() - timedelta(days=400)
        )
        self.assertTrue(entries(target_id=str(user.pk)).exists())
        self.assertEqual(delete_expired_registrations(), 1)
        self.assertFalse(User.objects.filter(pk=user.pk).exists())
        self.assertFalse(LogEntry.objects.exists())

    def test_registering_again_replaces_the_unconfirmed_registration(self):
        from django.contrib.auth.models import User

        old = make_user("again", email="again@example.com", is_active=False)
        self.assertEqual(
            deletion.delete_registrations(User.objects.filter(pk=old.pk)), 1
        )
        self.assertFalse(LogEntry.objects.filter(actor_repr__contains="again").exists())
        self.assertFalse(LogEntry.objects.exists())


class HardDeleteTests(TestCase):
    def test_deleting_a_user_for_good_purges_their_log(self):
        staff = make_user("staff", is_staff=True)
        user = make_user("gone", email="gone@example.com")
        with audit.scope(actor=staff):
            user.last_name = "Gone"
            user.save()
        with audit.scope(actor=user):
            staff.first_name = "Boss"
            staff.save()
        user.delete()
        dump = " ".join(
            str(e.changes) + e.target_repr + e.actor_repr
            for e in LogEntry.objects.all()
        )
        self.assertNotIn("gone", dump.lower())
        self.assertFalse(
            entries(target_type__model__in=["referee", "account"])
            .filter(target_repr__contains="gone")
            .exists()
        )
        # Entries they made stay, without their name.
        boss = entries(target_id=str(staff.pk), target_type__model="user").last()
        self.assertEqual(boss.actor_repr, "Deleted user")
