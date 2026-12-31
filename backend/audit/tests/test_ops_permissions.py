from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from ref_sys.tests.factories import grant
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user
from ref_sys.tests.factories import member_of


class TestOperationsPages(APITestCase):
    """The audit log, the error log and the jobs take permissions, not the flag."""

    urls = ["audit-log", "error-log", "worker-runs", "worker-schedules"]

    def get(self, user, name):
        self.client.force_authenticate(user)
        return self.client.get(reverse(name)).status_code

    def test_the_staff_flag_alone_opens_nothing(self):
        user = make_user("flag", is_staff=True, system_admin=False)
        for name in self.urls:
            with self.subTest(url=name):
                self.assertEqual(self.get(user, name), status.HTTP_403_FORBIDDEN)

    def test_the_system_admin_group_opens_them(self):
        user = member_of("boss", "System Administrators", is_staff=True)
        for name in self.urls:
            with self.subTest(url=name):
                self.assertEqual(self.get(user, name), status.HTTP_200_OK)

    def test_superusers_open_them(self):
        root = make_superuser()
        for name in self.urls:
            with self.subTest(url=name):
                self.assertEqual(self.get(root, name), status.HTTP_200_OK)

    def test_each_page_takes_its_own_permission(self):
        user = grant(make_user("reader"), "view_logentry")
        self.assertEqual(self.get(user, "audit-log"), status.HTTP_200_OK)
        for name in ("error-log", "worker-runs"):
            with self.subTest(url=name):
                self.assertEqual(self.get(user, name), status.HTTP_403_FORBIDDEN)
        user = grant(make_user("jobs"), "manage_tasks")
        self.assertEqual(self.get(user, "worker-runs"), status.HTTP_200_OK)
        self.assertEqual(self.get(user, "audit-log"), status.HTTP_403_FORBIDDEN)

    def test_category_groups_open_none(self):
        user = member_of("admin", "Region 1 Admin", "Region 1 Observer")
        for name in self.urls:
            with self.subTest(url=name):
                self.assertEqual(self.get(user, name), status.HTTP_403_FORBIDDEN)

    def test_the_system_admin_group_holds_the_permissions(self):
        codenames = set(
            Group.objects.get(name="System Administrators").permissions.values_list(
                "codename", flat=True
            )
        )
        self.assertTrue(
            {"view_logentry", "view_errorlog", "change_errorlog", "manage_tasks"}
            <= codenames
        )
