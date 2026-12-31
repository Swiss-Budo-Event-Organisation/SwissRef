from django.contrib.auth.models import Group
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase
from django.test import TransactionTestCase

from competition import permissions
from competition.models import CompetitionCategory
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user
from ref_sys.tests.factories import member_of


class TestSystemAdminGroup(TestCase):
    def setUp(self):
        self.region1 = CompetitionCategory.objects.get(name="Region 1")
        self.region2 = CompetitionCategory.objects.get(name="Region 2")
        invitor = make_user("invitor").referee
        self.event = make_event("Region 2 only")
        self.day = make_competition(self.event, invitor, ["Region 2"])
        self.system_admin = member_of(
            "sysadmin", "System Administrators", is_staff=True
        )
        self.flag_only = make_user("flag", is_staff=True, system_admin=False)
        self.admin = member_of("admin", "Region 1 Admin")

    def test_the_staff_flag_alone_grants_nothing(self):
        user = self.flag_only
        self.assertFalse(user.has_perm("competition.change_event", self.event))
        self.assertFalse(user.has_perm("competition.manage_all_categories"))
        self.assertFalse(permissions.administered_categories(user).exists())
        self.assertFalse(permissions.can_invite(user, self.day))
        self.assertFalse(user.has_perm("competition.add_event"))

    def test_the_system_admin_acts_in_every_category(self):
        user = self.system_admin
        for perm in ("change_event", "delete_event", "view_event"):
            self.assertTrue(user.has_perm(f"competition.{perm}", self.event))
        self.assertTrue(user.has_perm("competition.change_competition", self.day))
        self.assertEqual(
            set(permissions.administered_categories(user)),
            set(CompetitionCategory.objects.all()),
        )
        self.assertTrue(permissions.can_invite(user, self.day))
        self.assertTrue(permissions.administers_any(user, [self.region2]))

    def test_the_scope_of_a_category_admin_stays(self):
        self.assertFalse(self.admin.has_perm("competition.change_event", self.event))
        self.assertFalse(self.admin.has_perm("competition.manage_all_categories"))
        self.assertEqual(
            list(permissions.administered_categories(self.admin)), [self.region1]
        )

    def test_superusers_keep_everything(self):
        root = make_superuser()
        self.assertTrue(root.has_perm("competition.change_event", self.event))
        self.assertTrue(permissions.can_invite(root, self.day))

    def test_the_permission_is_inactive_for_inactive_users(self):
        user = member_of(
            "gone", "System Administrators", is_staff=True, is_active=False
        )
        self.assertFalse(user.has_perm("competition.change_event", self.event))
        self.assertFalse(user.has_perm("competition.manage_all_categories"))

    def test_category_groups_do_not_grant_the_wide_permissions(self):
        wide = {
            "manage_all_categories",
            "invite_any_competition",
            "grade_all_events",
            "edit_locked_records",
            "purge_application",
        }
        groups = Group.objects.filter(permissions__codename__in=wide)
        self.assertEqual(
            list(groups.values_list("name", flat=True).distinct()),
            ["System Administrators"],
        )

    def test_the_system_admin_has_no_other_rights(self):
        # What staff members never had by being staff.
        codenames = set(
            Group.objects.get(name="System Administrators").permissions.values_list(
                "codename", flat=True
            )
        )
        for codename in ("delete_grade", "change_competitioncategory", "send_email"):
            self.assertNotIn(codename, codenames)


class TestCommissionMigration(TransactionTestCase):
    """Staff members are added to the commission group; the group can be undone."""

    # Keeps the data the migrations create (groups, licenses) for later tests.
    serialized_rollback = True

    BEFORE = [("competition", "0012_apply_permission")]
    AFTER = [("competition", "0013_commission_group")]

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        self.migrate(executor.loader.graph.leaf_nodes())

    def test_staff_members_join_the_group(self):
        apps = self.migrate(self.BEFORE)
        User = apps.get_model("auth", "User")
        User.objects.create(username="boss", is_staff=True)
        User.objects.create(username="plain")
        Group = apps.get_model("auth", "Group")
        Group.objects.filter(name="Commission").delete()

        apps = self.migrate(self.AFTER)
        Group = apps.get_model("auth", "Group")
        group = Group.objects.get(name="Commission")
        self.assertEqual(
            list(group.user_set.values_list("username", flat=True)), ["boss"]
        )
        self.assertTrue(
            group.permissions.filter(codename="manage_all_categories").exists()
        )

        apps = self.migrate(self.BEFORE)
        group = apps.get_model("auth", "Group").objects.get(name="Commission")
        self.assertFalse(group.user_set.exists())
        self.assertFalse(group.permissions.exists())


class TestRenameMigration(TransactionTestCase):
    """The group is renamed in place, and the old name can be restored."""

    serialized_rollback = True

    BEFORE = [("competition", "0013_commission_group")]
    AFTER = [("competition", "0014_rename_commission_group")]

    migrate = TestCommissionMigration.migrate
    tearDown = TestCommissionMigration.tearDown

    def members(self, apps, name):
        group = apps.get_model("auth", "Group").objects.get(name=name)
        return group.pk, list(group.user_set.values_list("username", flat=True))

    def test_the_group_keeps_its_members_and_permissions(self):
        apps = self.migrate(self.BEFORE)
        group = apps.get_model("auth", "Group").objects.get(name="Commission")
        group.user_set.add(apps.get_model("auth", "User").objects.create(username="a"))
        permissions = set(group.permissions.values_list("pk", flat=True))

        apps = self.migrate(self.AFTER)
        Group = apps.get_model("auth", "Group")
        renamed = Group.objects.get(name="System Administrators")
        self.assertEqual(renamed.pk, group.pk)
        self.assertEqual(
            set(renamed.permissions.values_list("pk", flat=True)), permissions
        )
        self.assertEqual(self.members(apps, "System Administrators"), (group.pk, ["a"]))
        self.assertFalse(Group.objects.filter(name="Commission").exists())

        apps = self.migrate(self.BEFORE)
        self.assertEqual(self.members(apps, "Commission"), (group.pk, ["a"]))

    def test_a_group_with_the_new_name_is_set_aside(self):
        apps = self.migrate(self.BEFORE)
        User = apps.get_model("auth", "User")
        Group = apps.get_model("auth", "Group")
        old = Group.objects.get(name="Commission")
        old.user_set.add(User.objects.create(username="a"))
        other = Group.objects.create(name="System Administrators")
        other.user_set.add(User.objects.create(username="b"))

        apps = self.migrate(self.AFTER)
        self.assertEqual(self.members(apps, "System Administrators"), (old.pk, ["a"]))
        self.assertEqual(
            self.members(apps, "System Administrators (previous)"), (other.pk, ["b"])
        )

        apps = self.migrate(self.BEFORE)
        self.assertEqual(self.members(apps, "Commission"), (old.pk, ["a"]))
        self.assertEqual(self.members(apps, "System Administrators"), (other.pk, ["b"]))


class TestSystemAdminUserPermissions(TestCase):
    def setUp(self):
        self.system_admin = member_of(
            "sysadmin", "System Administrators", is_staff=True
        )
        self.flag_only = make_user("flag", is_staff=True, system_admin=False)
        self.other = make_user("other")

    def test_the_system_admin_holds_the_user_permissions(self):
        codenames = set(
            Group.objects.get(name="System Administrators").permissions.values_list(
                "codename", flat=True
            )
        )
        self.assertTrue(
            {
                "deactivate_user",
                "reset_security",
                "assign_groups",
                "view_full_profiles",
                "view_all_examinations",
            }
            <= codenames
        )
        # Not what staff members never had.
        for codename in ("change_user", "delete_user", "approve_account"):
            self.assertNotIn(codename, codenames)

    def test_the_staff_flag_alone_grants_nothing(self):
        from accounts import permissions as accounts_permissions

        user = self.flag_only
        self.assertFalse(accounts_permissions.can_set_active(user, self.other))
        self.assertFalse(accounts_permissions.can_reset_security(user, self.other))
        self.assertFalse(accounts_permissions.can_list_groups(user))
        self.assertTrue(
            accounts_permissions.can_set_active(self.system_admin, self.other)
        )
        self.assertTrue(
            accounts_permissions.can_reset_security(self.system_admin, self.other)
        )

    def test_nobody_else_holds_them(self):
        groups = Group.objects.filter(
            permissions__codename__in=["deactivate_user", "reset_security"]
        )
        self.assertEqual(
            list(groups.values_list("name", flat=True).distinct()),
            ["System Administrators"],
        )
