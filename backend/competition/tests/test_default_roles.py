from django.contrib.auth.models import Group
from django.test import TestCase

from competition.models import CompetitionCategory
from referee.models import RefereeLicense


class TestDefaultCategoriesAndRoles(TestCase):
    def test_categories_linked_to_groups(self):
        region1 = CompetitionCategory.objects.get(name="Region 1")
        self.assertEqual(region1.admins.name, "Region 1 Admin")
        self.assertEqual(region1.observers.name, "Region 1 Observer")
        national = CompetitionCategory.objects.get(name="National")
        self.assertEqual(national.admins.name, "National Admin")
        self.assertEqual(national.observers.name, "National Observer")
        self.assertTrue(CompetitionCategory.objects.filter(name="Adapted Judo"))
        self.assertTrue(CompetitionCategory.objects.filter(name="International"))

    def test_examiner_groups_linked_to_licenses(self):
        expected = {
            "IJF Intercontinental": "Examiner International",
            "IJF Continental": "Examiner International",
            "National A": "Examiner National",
            "National B": "Examiner National",
            "Regional": "Examiner Regional",
        }
        for license, group in expected.items():
            self.assertEqual(
                RefereeLicense.objects.get(name=license).examiners.name, group
            )

    def test_only_national_admin_may_edit_licenses(self):
        for codename in ["add_refereelicense", "change_refereelicense"]:
            groups = Group.objects.filter(permissions__codename=codename)
            self.assertEqual(
                list(groups.values_list("name", flat=True)), ["National Admin"]
            )

    def test_admins_cannot_edit_categories(self):
        self.assertFalse(
            Group.objects.filter(
                permissions__codename__in=[
                    "add_competitioncategory",
                    "change_competitioncategory",
                    "delete_competitioncategory",
                ]
            ).exists()
        )

    def test_admin_and_observer_groups_may_send_emails(self):
        groups = Group.objects.filter(permissions__codename="send_email")
        categories = CompetitionCategory.objects.all()
        self.assertEqual(
            set(groups.values_list("name", flat=True)),
            set(categories.values_list("admins__name", flat=True))
            | set(categories.values_list("observers__name", flat=True)),
        )

    def test_only_member_groups_may_apply(self):
        groups = Group.objects.filter(permissions__codename="apply_competition")
        categories = CompetitionCategory.objects.all()
        self.assertEqual(
            set(groups.values_list("name", flat=True)),
            set(categories.values_list("members__name", flat=True)),
        )

    def test_only_observer_groups_may_change_grades(self):
        groups = Group.objects.filter(permissions__codename="change_grade")
        self.assertEqual(
            set(groups.values_list("name", flat=True)),
            set(CompetitionCategory.objects.values_list("observers__name", flat=True)),
        )
