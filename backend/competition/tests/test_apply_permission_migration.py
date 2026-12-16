from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [("competition", "0011_index_event_and_competition_start")]
AFTER = [("competition", "0012_apply_permission")]


class TestGrantApplyPermission(TransactionTestCase):
    """Everyone who could apply keeps the right: member groups get the permission."""

    # Keeps the data the migrations create (groups, licenses) for later tests.
    serialized_rollback = True

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        self.migrate(executor.loader.graph.leaf_nodes())

    def holders(self, apps):
        Group = apps.get_model("auth", "Group")
        return set(
            Group.objects.filter(permissions__codename="apply_competition").values_list(
                "name", flat=True
            )
        )

    def test_member_groups_get_it_and_lose_it_again(self):
        apps = self.migrate(BEFORE)
        self.assertEqual(self.holders(apps), set())

        apps = self.migrate(AFTER)
        CompetitionCategory = apps.get_model("competition", "CompetitionCategory")
        expected = set(
            CompetitionCategory.objects.values_list("members__name", flat=True)
        )
        self.assertTrue(expected)
        self.assertEqual(self.holders(apps), expected)

        apps = self.migrate(BEFORE)
        self.assertEqual(self.holders(apps), set())
