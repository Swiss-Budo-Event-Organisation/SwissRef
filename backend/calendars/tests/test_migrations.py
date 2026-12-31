"""The data migration that removes the feeds of accounts deleted earlier."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class TestRemoveFeedsOfDeletedAccounts(TransactionTestCase):
    # Keeps the data the migrations create (groups, licenses) for later tests.
    serialized_rollback = True

    before = [
        ("accounts", "0006_commission_user_permissions"),
        ("calendars", "0001_initial"),
    ]
    after = [
        ("accounts", "0006_commission_user_permissions"),
        ("calendars", "0002_remove_feeds_of_deleted_accounts"),
    ]

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def test_only_feeds_of_deleted_accounts_are_removed(self):
        self.addCleanup(self.migrate, self.after)
        apps = self.migrate(self.before)
        User = apps.get_model("auth", "User")
        Account = apps.get_model("accounts", "Account")
        CalendarFeed = apps.get_model("calendars", "CalendarFeed")
        # Deleted, deactivated only, and without an account entry.
        for name, deleted in (("gone", True), ("off", False), ("plain", None)):
            user = User.objects.create(username=name, is_active=deleted is None)
            if deleted is not None:
                Account.objects.create(user=user, deleted=deleted)
            CalendarFeed.objects.create(user=user, token=name)

        apps = self.migrate(self.after)

        CalendarFeed = apps.get_model("calendars", "CalendarFeed")
        self.assertEqual(
            sorted(CalendarFeed.objects.values_list("token", flat=True)),
            ["off", "plain"],
        )
