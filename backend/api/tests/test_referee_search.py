"""The referee list narrowed down to examiners and by a search (#199)."""

from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from ref_sys.tests.factories import make_user
from referee.models import RefereeLicense


class TestRefereeSearch(APITestCase):
    def setUp(self):
        self.user = make_user("john")
        self.examiner = make_user("erika")
        self.examiner.last_name = "Muster"
        self.examiner.save()
        group = Group.objects.create(name="Examiners")
        RefereeLicense.objects.create(name="Level 1", examiners=group)
        self.examiner.groups.add(group)
        # In the group of a second license too: still listed once.
        other = Group.objects.create(name="More examiners")
        RefereeLicense.objects.create(name="Level 2", examiners=other)
        self.examiner.groups.add(other)
        self.client.force_authenticate(self.user)

    def ids(self, **params):
        response = self.client.get(reverse("referee-list"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        rows = data["results"] if isinstance(data, dict) else data
        return [row["id"] for row in rows]

    def test_everyone_without_criteria(self):
        ids = self.ids()
        self.assertIn(self.user.referee.pk, ids)
        self.assertIn(self.examiner.referee.pk, ids)

    def test_only_examiners(self):
        self.assertEqual(self.ids(examiner="true"), [self.examiner.referee.pk])

    def test_search_by_name(self):
        self.assertEqual(self.ids(search="must"), [self.examiner.referee.pk])
        self.assertEqual(self.ids(search="nobody"), [])

    def test_search_among_examiners(self):
        self.assertEqual(self.ids(search="john", examiner="true"), [])
        self.assertEqual(
            self.ids(search="erika", examiner="true"), [self.examiner.referee.pk]
        )
