"""
The expense form of an event: who is listed under which role, the days a
referee is invited to, the bank details and who may download it.
"""

import io
from datetime import datetime
from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.test import SimpleTestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework import status
from rest_framework.test import APITestCase

from competition import expenses
from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Application
from competition.models import CompetitionCategory
from competition.models import InvitedReferee
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user

Role = InvitedReferee.Role
Status = Application.Status


def referee(username, first_name, last_name, iban=""):
    user = make_user(username, first_name=first_name, last_name=last_name)
    user.referee.iban = iban
    user.referee.save()
    return user.referee


class ExpensesTestCase(APITestCase):
    def setUp(self):
        self.invitor = make_user("invitor")
        self.event = make_event()
        self.day1 = make_competition(self.event, self.invitor.referee)
        self.day2 = make_competition(
            self.event,
            self.invitor.referee,
            start=self.event.start + timedelta(days=1),
        )
        self.anna = referee("anna", "Anna", "Arm", iban="CH93 0076 2011 6238 5295 7")
        self.ben = referee("ben", "Ben", "Bein")
        self.cleo = referee("cleo", "Cleo", "Clinch")
        self.dan = referee("dan", "Dan", "Dojo")
        self.eva = referee("eva", "Eva", "Erste")
        self.fred = referee("fred", "Fred", "Arm")
        national = CompetitionCategory.objects.get(name="National")
        self.cleo.user.groups.add(national.observers)

    def invite(self, competition, *referees, send=True):
        invitation = save_invitation(competition, referees, subject="Invitation")
        if send:
            send_invitation(invitation)
        return invitation


class TestForm(ExpensesTestCase):
    def test_sections_by_role_and_surname(self):
        self.invite(
            self.day1,
            (self.eva, Role.SPORT_COMMISSIONER),
            (self.dan, Role.CANDIDATE),
            (self.cleo, Role.OBSERVER),
            self.ben,
            self.fred,
            self.anna,
            (self.invitor.referee, Role.HEAD_REFEREE),
        )
        form = expenses.build_form(self.event)
        self.assertEqual(
            [(s.role, [p.referee for p in s.people]) for s in form.sections],
            [
                (Role.HEAD_REFEREE, [self.invitor.referee]),
                (Role.OBSERVER, [self.cleo]),
                (Role.REFEREE, [self.anna, self.fred, self.ben]),
                (Role.CANDIDATE, [self.dan]),
                (Role.SPORT_COMMISSIONER, [self.eva]),
            ],
        )

    def test_exam_candidates_come_before_candidates(self):
        self.invite(
            self.day1, (self.dan, Role.CANDIDATE), (self.eva, Role.EXAM_CANDIDATE)
        )
        form = expenses.build_form(self.event)
        self.assertEqual(
            [s.role for s in form.sections], [Role.EXAM_CANDIDATE, Role.CANDIDATE]
        )

    def test_days_are_those_invited_to(self):
        self.invite(self.day1, self.anna, self.ben)
        self.invite(self.day2, self.anna)
        form = expenses.build_form(self.event)
        days = {p.referee: p.days for p in form.people}
        self.assertEqual(days[self.anna], {self.day1.pk, self.day2.pk})
        self.assertEqual(days[self.ben], {self.day1.pk})

    def test_unsent_invitation_lists_nobody(self):
        self.invite(self.day1, self.anna, send=False)
        self.assertEqual(expenses.build_form(self.event).people, [])

    def test_first_role_wins_for_several_days(self):
        self.invite(self.day1, (self.anna, Role.OBSERVER))
        self.invite(self.day2, (self.anna, Role.HEAD_REFEREE))
        form = expenses.build_form(self.event)
        self.assertEqual([s.role for s in form.sections], [Role.HEAD_REFEREE])

    def test_attended_only_once_recorded(self):
        self.invite(self.day1, self.anna, self.ben)
        self.invite(self.day2, self.anna, self.ben)
        self.assertEqual(
            {p.referee for p in expenses.build_form(self.event).people},
            {self.anna, self.ben},
        )
        Application.objects.filter(competition=self.day1, user=self.anna).update(
            status=Status.PARTICIPATED
        )
        Application.objects.filter(competition=self.day1, user=self.ben).update(
            status=Status.NOSHOW
        )
        days = {p.referee: p.days for p in expenses.build_form(self.event).people}
        # Day 1 is recorded: only Anna attended. Day 2 is still the invitation.
        self.assertEqual(days[self.anna], {self.day1.pk, self.day2.pk})
        self.assertEqual(days[self.ben], {self.day2.pk})

    def test_person_without_address_has_empty_cell(self):
        self.invite(self.day1, self.ben)
        person = expenses.build_form(self.event).people[0]
        self.assertEqual(expenses.person_cells(person, True)[1:], ["", ""])


class TestNoRoleColumn(ExpensesTestCase):
    def test_role_is_only_in_the_section_headings(self):
        self.invite(self.day1, (self.anna, Role.HEAD_REFEREE))
        form = expenses.build_form(self.event)
        person = form.people[0]
        self.assertNotIn(
            str(Role.HEAD_REFEREE.label), expenses.person_cells(person, False)
        )
        self.assertNotIn("Role", expenses.fixed_headers(False))
        self.assertEqual(form.sections[0].label, str(Role.HEAD_REFEREE.label))


class TestFiles(ExpensesTestCase):
    def setUp(self):
        super().setUp()
        self.invite(self.day1, self.anna, self.ben)
        self.invite(self.day2, self.anna)

    def sheet(self, include_iban, include_address=True):
        data = expenses.render_xlsx(
            expenses.build_form(self.event, include_iban, include_address)
        )
        return load_workbook(io.BytesIO(data)).active

    def rows(self, sheet):
        return [[c.value for c in row] for row in sheet.iter_rows()]

    def test_pdf_is_landscape_a4(self):
        data = expenses.render_pdf(expenses.build_form(self.event, True))
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertIn(b"/MediaBox [ 0 0 841.8898 595.2756 ]", data)  # A4 landscape

    def test_xlsx_has_event_details_and_names(self):
        values = [v for row in self.rows(self.sheet(False)) for v in row]
        self.assertIn("Test Event", values)
        self.assertIn("Anna Arm", values)

    def test_addresses_only_when_asked_for(self):
        without = self.sheet(False, include_address=False)
        header = next(r for r in without.iter_rows() if r[0].value == "Name")
        self.assertNotIn("Address", [c.value for c in header])
        self.assertIn(
            "Address",
            [
                c.value
                for c in next(
                    r for r in self.sheet(False).iter_rows() if r[0].value == "Name"
                )
            ],
        )
        self.assertEqual(
            expenses.fixed_headers(True, include_address=False),
            ["Name", "Bank details (IBAN)"],
        )
        person = expenses.build_form(self.event).people[0]
        self.assertEqual(len(expenses.person_cells(person, False, False)), 1)
        self.assertTrue(
            expenses.render_pdf(
                expenses.build_form(self.event, True, False)
            ).startswith(b"%PDF")
        )

    def test_xlsx_bank_details_only_when_asked_for(self):
        iban = "CH93 0076 2011 6238 5295 7"
        without = [v for row in self.rows(self.sheet(False)) for v in row]
        with_iban = [v for row in self.rows(self.sheet(True)) for v in row]
        self.assertNotIn(iban, without)
        self.assertIn(iban, with_iban)

    def test_xlsx_greys_out_days_not_invited_to_and_sums(self):
        sheet = self.sheet(False)
        ben_row = next(r for r in sheet.iter_rows() if r[0].value == "Ben Bein")
        # Columns: 2 fixed, travel, accommodation / meals, one per day, total.
        self.assertEqual(ben_row[5].fill.fgColor.rgb, "00D9D9D9")
        self.assertNotEqual(ben_row[4].fill.fgColor.rgb, "00D9D9D9")
        self.assertNotEqual(ben_row[2].fill.fgColor.rgb, "00D9D9D9")
        self.assertEqual(ben_row[6].value, f"=SUM(C{ben_row[0].row}:F{ben_row[0].row})")

    def test_xlsx_has_one_column_per_cost_and_day(self):
        sheet = self.sheet(False)
        header = next(r for r in sheet.iter_rows() if r[0].value == "Name")
        labels = [c.value for c in header if c.value]
        self.assertEqual(
            labels,
            [
                "Name",
                "Address",
                "Travel",
                "Accommodation / meals",
                "Referee expenses",
                "Total",
                "Signature",
            ],
        )


class TestFilename(ExpensesTestCase):
    def test_names_the_event_and_its_start_date(self):
        self.event.name = "Swiss Open 2027"
        # Fixed local midday: a start derived from now() lands on the next local
        # day when the test runs between 22:00 and 24:00 UTC.
        self.event.start = timezone.make_aware(datetime(2027, 3, 14, 12, 0))
        self.assertEqual(
            expenses.filename(self.event, "pdf"),
            "2027-03-14_expenses-swiss-open-2027.pdf",
        )

    def test_download_uses_it(self):
        self.invite(self.day1, self.anna)
        self.client.force_authenticate(self.invitor)
        response = self.client.get(reverse("event-expenses-xlsx", args=[self.event.pk]))
        self.assertIn(
            expenses.filename(self.event, "xlsx"), response["Content-Disposition"]
        )


class TestCorsExposesFilename(SimpleTestCase):
    def test_browser_may_read_the_file_name(self):
        # Cross-origin, the app only sees the name in this header if exposed.
        self.assertIn("Content-Disposition", settings.CORS_EXPOSE_HEADERS)


class TestDownload(ExpensesTestCase):
    def setUp(self):
        super().setUp()
        self.invite(self.day1, (self.anna, Role.HEAD_REFEREE), self.ben)
        self.pdf = reverse("event-expenses-pdf", args=[self.event.pk])
        self.xlsx = reverse("event-expenses-xlsx", args=[self.event.pk])

    def get(self, user, url, **params):
        self.client.force_authenticate(user)
        return self.client.get(url, params)

    def test_requires_login(self):
        self.assertEqual(
            self.client.get(self.pdf).status_code, status.HTTP_401_UNAUTHORIZED
        )

    def test_invitor_head_referee_and_staff_may_download(self):
        staff = make_superuser()
        for user in (self.invitor, self.anna.user, staff):
            for url in (self.pdf, self.xlsx):
                with self.subTest(user=user.username, url=url):
                    response = self.get(user, url)
                    self.assertEqual(response.status_code, status.HTTP_200_OK)
                    self.assertIn("attachment", response["Content-Disposition"])

    def test_content_types(self):
        self.assertEqual(
            self.get(self.invitor, self.pdf)["Content-Type"], "application/pdf"
        )
        self.assertIn(
            "spreadsheetml", self.get(self.invitor, self.xlsx)["Content-Type"]
        )

    def test_others_may_not_download(self):
        outsider = make_user("outsider")
        for user in (self.ben.user, outsider):
            with self.subTest(user=user.username):
                response = self.get(user, self.pdf)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_head_referee_may_include_bank_details(self):
        response = self.get(self.anna.user, self.xlsx, iban=1)
        sheet = load_workbook(io.BytesIO(response.content)).active
        values = [c.value for row in sheet.iter_rows() for c in row]
        self.assertIn("CH93 0076 2011 6238 5295 7", values)

    def test_addresses_are_off_by_default_and_asked_for_with_a_flag(self):
        labels = lambda response: [  # noqa: E731
            c.value
            for row in load_workbook(io.BytesIO(response.content)).active.iter_rows()
            for c in row
        ]
        self.assertNotIn("Address", labels(self.get(self.invitor, self.xlsx)))
        self.assertIn("Address", labels(self.get(self.invitor, self.xlsx, address=1)))

    def test_bank_details_are_off_by_default(self):
        response = self.get(self.invitor, self.xlsx)
        sheet = load_workbook(io.BytesIO(response.content)).active
        values = [c.value for row in sheet.iter_rows() for c in row]
        self.assertNotIn("CH93 0076 2011 6238 5295 7", values)

    def test_unknown_event(self):
        url = reverse("event-expenses-pdf", args=[0])
        self.assertEqual(
            self.get(self.invitor, url).status_code, status.HTTP_404_NOT_FOUND
        )


class TestEventFlag(ExpensesTestCase):
    def flag(self, user):
        self.client.force_authenticate(user)
        response = self.client.get(reverse("event-detail", args=[self.event.pk]))
        return response.data["can_download_expenses"]

    def test_flag_follows_the_permission(self):
        self.invite(self.day1, (self.anna, Role.HEAD_REFEREE), self.ben)
        self.assertTrue(self.flag(self.invitor))
        self.assertTrue(self.flag(self.anna.user))
        self.assertFalse(self.flag(self.ben.user))


class TestQueryCount(ExpensesTestCase):
    """The number of queries does not grow with the competitions or referees."""

    def count(self, user, url):
        self.client.force_authenticate(user)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return len(queries)

    created = 0

    def fill(self, competitions, referees):
        for _ in range(competitions):
            self.created += 1
            i = self.created
            day = make_competition(
                self.event,
                self.invitor.referee,
                start=self.event.start + timedelta(days=i + 2),
            )
            self.invite(
                day,
                *[referee(f"r{i}-{j}", f"R{j}", f"Ref{i}") for j in range(referees)],
            )

    def test_pdf_queries_do_not_grow(self):
        url = reverse("event-expenses-pdf", args=[self.event.pk])
        self.fill(1, 2)
        for user in (self.invitor, make_superuser()):
            with self.subTest(user=user.username):
                self.count(user, url)  # fills the caches
                small = self.count(user, url)
                self.fill(3, 5)
                large = self.count(user, url)
                self.assertEqual(small, large)
