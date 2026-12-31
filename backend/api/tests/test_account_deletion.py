"""Deactivating, deleting and anonymising accounts (#74)."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core import mail
from django.urls import reverse
from django.utils import timezone
from django.utils import translation
from rest_framework import status
from rest_framework.test import APITestCase

from accounts import deletion
from accounts.models import ANONYMISE_AFTER_DAYS
from accounts.tasks import anonymise_deleted_accounts
from accounts.tasks import delete_expired_registrations
from calendars.models import CalendarFeed
from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Application
from competition.models import Grade
from helper.models import Address
from ref_sys.tests.factories import grant
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import RefereeLicense


class AccountsTestCase(APITestCase):
    def setUp(self):
        self.staff = make_user(
            "staff", first_name="Sam", last_name="Staff", is_staff=True
        )
        self.jane = make_user(
            "jane", first_name="Jane", last_name="Roe", email="jane@example.com"
        )
        self.john = make_user("john", first_name="John", last_name="Doe")

    def profile_ids(self, user):
        self.client.force_authenticate(user)
        response = self.client.get(reverse("profile-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return {row["id"]: row for row in response.data}

    def referee_ids(self, user):
        self.client.force_authenticate(user)
        response = self.client.get(reverse("referee-list"))
        return {row["id"] for row in response.data}

    def deactivate(self, user, active=False, by=None):
        self.client.force_authenticate(by or self.staff)
        return self.client.post(
            reverse("user-active", args=[user.pk]), {"active": active}, format="json"
        )

    def delete_own(self, user, confirm):
        self.client.force_authenticate(user)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                reverse("user-delete-own"), {"confirm": confirm}, format="json"
            )


class TestDeactivation(AccountsTestCase):
    def test_staff_deactivate_and_reactivate(self):
        response = self.deactivate(self.jane)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.jane.refresh_from_db()
        self.assertFalse(self.jane.is_active)
        self.assertTrue(self.jane.account.is_deactivated)
        # They cannot log in.
        self.assertFalse(self.client.login(username="jane", password="s3cret-Pa55word"))

        response = self.deactivate(self.jane, active=True)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.jane.refresh_from_db()
        self.assertTrue(self.jane.is_active)
        self.assertTrue(self.client.login(username="jane", password="s3cret-Pa55word"))

    def test_only_staff(self):
        response = self.deactivate(self.jane, by=self.john)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.jane.refresh_from_db()
        self.assertTrue(self.jane.is_active)

    def test_not_oneself(self):
        response = self.deactivate(self.staff)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_listed_with_their_status_for_staff_only(self):
        self.deactivate(self.jane)
        listed = self.profile_ids(self.staff)
        self.assertIn(self.jane.pk, listed)
        self.assertFalse(listed[self.jane.pk]["is_active"])
        self.assertTrue(listed[self.john.pk]["is_active"])
        self.assertNotIn(self.jane.pk, self.profile_ids(self.john))

    def test_registrations_are_not_listed(self):
        self.jane.is_active = False
        self.jane.save()
        self.jane.account.approved = None
        self.jane.account.save()
        self.assertNotIn(self.jane.pk, self.profile_ids(self.staff))

    def test_not_offered_as_referees(self):
        self.deactivate(self.jane)
        self.assertNotIn(self.jane.referee.pk, self.referee_ids(self.staff))
        self.assertIn(self.john.referee.pk, self.referee_ids(self.staff))


class TestDeleteOwnAccount(AccountsTestCase):
    def test_delete(self):
        response = self.delete_own(self.jane, "Jane Roe")

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.jane.refresh_from_db()
        self.assertTrue(self.jane.account.deleted)
        self.assertFalse(self.jane.is_active)
        self.assertFalse(self.client.login(username="jane", password="s3cret-Pa55word"))
        [message] = mail.outbox
        self.assertEqual(message.to, ["jane@example.com"])
        self.assertIn("You deleted your SwissRef account.", message.body)

    def test_needs_the_name(self):
        response = self.delete_own(self.jane, "jane")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.jane.refresh_from_db()
        self.assertFalse(self.jane.account.deleted)
        self.assertTrue(self.jane.is_active)

    def test_the_username_without_a_name(self):
        user = make_user("nameless")
        response = self.delete_own(user, "nameless")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_not_while_inviting(self):
        make_competition(make_event("Swiss Open"), self.jane.referee)
        response = self.delete_own(self.jane, "Jane Roe")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("Swiss Open", str(response.data["detail"]))

    def test_anonymous(self):
        response = self.client.post(reverse("user-delete-own"), {"confirm": "x"})
        self.assertIn(
            response.status_code,
            [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN],
        )


class TestCalendarFeed(AccountsTestCase):
    """A deleted account loses its feed, and with it the link, right away."""

    def turn_on(self, user):
        feed = CalendarFeed.objects.create(user=user, enabled=True)
        return reverse("calendar-feed-file", kwargs={"token": feed.token})

    def test_deletion_removes_the_feed(self):
        url = self.turn_on(self.jane)
        self.turn_on(self.john)
        self.assertEqual(self.delete_own(self.jane, "Jane Roe").status_code, 204)
        self.assertFalse(CalendarFeed.objects.filter(user=self.jane).exists())
        self.assertTrue(CalendarFeed.objects.filter(user=self.john).exists())

        # Undoing the deletion doesn't bring the link back; a new one can be made.
        deletion.restore_account(self.jane)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_authenticate(self.jane)
        response = self.client.put(
            reverse("calendar-feed"), {"enabled": True}, format="json"
        )
        self.assertNotIn(url, response.json()["url"])

    def test_deactivation_keeps_the_feed(self):
        self.turn_on(self.jane)
        self.deactivate(self.jane)
        self.assertTrue(CalendarFeed.objects.filter(user=self.jane).exists())

    def test_anonymisation_removes_a_feed_left_over(self):
        deletion.delete_account(self.jane, notify=False)
        self.turn_on(self.jane)
        deletion.anonymise(self.jane)
        self.assertFalse(CalendarFeed.objects.filter(user=self.jane).exists())


class TestStaffDeletes(AccountsTestCase):
    def setUp(self):
        super().setUp()
        self.staff = grant(self.staff, "delete_user")

    def delete(self, user, confirm, **data):
        self.client.force_authenticate(self.staff)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.delete(
                reverse("user-manage", args=[user.pk]),
                {"confirm": confirm, **data},
                format="json",
            )

    def test_notifies_the_user(self):
        response = self.delete(self.jane, "Jane Roe")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        [message] = mail.outbox
        self.assertIn("Sam Staff deleted your SwissRef account.", message.body)

    def test_without_notification(self):
        response = self.delete(self.jane, "Jane Roe", notify=False)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(mail.outbox, [])

    def test_deleted_accounts_are_hidden(self):
        self.delete(self.jane, "Jane Roe")
        self.assertNotIn(self.jane.pk, self.profile_ids(self.staff))
        self.assertNotIn(self.jane.referee.pk, self.referee_ids(self.staff))
        # Nor can they be managed or reactivated any more.
        response = self.deactivate(self.jane, active=True)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_deleted_accounts_are_not_pruned_as_registrations(self):
        self.delete(self.jane, "Jane Roe")
        self.jane.refresh_from_db()
        self.jane.account.refresh_from_db()
        self.jane.account.approved = None
        self.jane.account.save()
        User.objects.filter(pk=self.jane.pk).update(
            date_joined=timezone.now() - timedelta(days=400)
        )
        delete_expired_registrations()
        self.assertTrue(User.objects.filter(pk=self.jane.pk).exists())


class TestAnonymisation(AccountsTestCase):
    def setUp(self):
        super().setUp()
        referee = self.jane.referee
        referee.address = Address.objects.create(street="Home Street", city="Thun")
        referee.phone = "031 000 00 00"
        referee.mobile = "079 000 00 00"
        referee.iban = "CH9300762011623852957"
        referee.dob = timezone.now().date() - timedelta(days=10000)
        referee.share_phone = True
        referee.save()

    def delete_ago(self, user, days):
        deletion.delete_account(user, notify=False)
        user.account.deleted_at = timezone.now() - timedelta(days=days)
        user.account.save()

    def test_after_a_year(self):
        address = self.jane.referee.address_id
        self.delete_ago(self.jane, ANONYMISE_AFTER_DAYS + 1)

        self.assertEqual(anonymise_deleted_accounts.delay().get(), 1)

        user = User.objects.get(pk=self.jane.pk)
        referee = user.referee
        self.assertEqual((user.first_name, user.last_name, user.email), ("", "", ""))
        self.assertEqual(user.username, f"deleted:{user.pk}")
        self.assertFalse(user.has_usable_password())
        self.assertIsNone(referee.address)
        self.assertFalse(Address.objects.filter(pk=address).exists())
        self.assertEqual((referee.phone, referee.mobile, referee.iban), ("", "", ""))
        self.assertIsNone(referee.dob)
        self.assertFalse(referee.share_phone)
        self.assertIsNotNone(user.account.anonymised)
        self.assertEqual(referee.name, "Deleted user")
        # Done once only.
        self.assertEqual(anonymise_deleted_accounts(), 0)

    def exam(self, license, date, **kwargs):
        return Examination.objects.create(
            candidate=self.jane.referee,
            license=RefereeLicense.objects.get(name=license),
            date=date,
            **kwargs,
        )

    def test_grades_go_only_the_highest_exam_stays(self):
        event = make_event("Swiss Open")
        competition = make_competition(event, self.john.referee)
        grade = Grade.objects.create(
            event=event, referee=self.jane.referee, grade=Decimal("8.50")
        )
        other = Grade.objects.create(
            event=event, referee=self.john.referee, grade=Decimal("7.00")
        )
        today = timezone.now().date()
        lower = self.exam("Regional", today - timedelta(days=900))
        failed = self.exam("National A", today - timedelta(days=50), passed=False)
        earlier = self.exam("National B", today - timedelta(days=600))
        highest = self.exam(
            "National B",
            today - timedelta(days=100),
            chief_examiner=self.john.referee,
            competition=competition,
            grade=grade,
        )
        self.delete_ago(self.jane, ANONYMISE_AFTER_DAYS + 1)
        # Kept while the account may still be restored.
        self.assertTrue(Grade.objects.filter(pk=grade.pk).exists())

        anonymise_deleted_accounts()

        self.assertFalse(Grade.objects.filter(pk=grade.pk).exists())
        self.assertTrue(Grade.objects.filter(pk=other.pk).exists())
        self.assertEqual(
            list(Examination.objects.filter(candidate=self.jane.referee)), [highest]
        )
        for exam in (lower, failed, earlier):
            self.assertFalse(Examination.objects.filter(pk=exam.pk).exists())
        highest.refresh_from_db()
        self.assertEqual(highest.date, today - timedelta(days=100))
        self.assertEqual(highest.chief_examiner, self.john.referee)
        # The competition stays, the grade goes.
        self.assertEqual(highest.competition, competition)
        self.assertIsNone(highest.grade)
        self.assertTrue(highest.passed)

    def test_the_kept_exam_loses_its_grade_and_notes(self):
        event = make_event("Swiss Open")
        competition = make_competition(event, self.john.referee)
        place = Address.objects.create(street="Dojo Street", city="Bern")
        grade = Grade.objects.create(
            event=event,
            referee=self.jane.referee,
            grade=Decimal("9.00"),
            admin_note="Administrative note",
            feedback_note="Feedback",
            personal_note="Personal note",
        )
        date = timezone.now().date() - timedelta(days=100)
        kept = self.exam(
            "National B",
            date,
            chief_examiner=self.john.referee,
            competition=competition,
            address=place,
            grade=grade,
        )
        self.delete_ago(self.jane, ANONYMISE_AFTER_DAYS + 1)

        anonymise_deleted_accounts()

        kept.refresh_from_db()
        self.assertEqual(kept.license.name, "National B")
        self.assertEqual(kept.date, date)
        self.assertEqual(kept.address, place)
        self.assertEqual(kept.chief_examiner, self.john.referee)
        self.assertEqual(kept.competition, competition)
        self.assertTrue(kept.passed)
        # The grade holds the notes, so both go.
        self.assertIsNone(kept.grade)
        self.assertFalse(Grade.objects.filter(pk=grade.pk).exists())
        self.assertFalse(Grade.objects.filter(referee=self.jane.referee).exists())

    def test_no_exam_stays_without_a_passed_one(self):
        today = timezone.now().date()
        self.exam("Regional", today - timedelta(days=50), passed=False)
        Grade.objects.create(event=None, referee=self.jane.referee)
        self.delete_ago(self.jane, ANONYMISE_AFTER_DAYS + 1)

        anonymise_deleted_accounts()

        self.assertFalse(Examination.objects.filter(candidate=self.jane.referee))
        self.assertFalse(Grade.objects.filter(referee=self.jane.referee))

    def test_not_within_the_year(self):
        self.delete_ago(self.jane, ANONYMISE_AFTER_DAYS - 1)
        self.assertEqual(anonymise_deleted_accounts(), 0)
        self.jane.refresh_from_db()
        self.assertEqual(self.jane.first_name, "Jane")

    def test_never_deactivated_accounts(self):
        deletion.set_active(self.jane, False)
        User.objects.filter(pk=self.jane.pk).update(
            date_joined=timezone.now() - timedelta(days=1000)
        )
        self.assertEqual(anonymise_deleted_accounts(), 0)
        self.jane.refresh_from_db()
        self.assertEqual(self.jane.referee.phone, "031 000 00 00")

    def test_earlier_invitations_show_deleted_user(self):
        competition = make_competition(make_event("Swiss Open"), self.john.referee)
        Application.objects.create(user=self.jane.referee, competition=competition)
        invitation = save_invitation(
            competition,
            [(self.john.referee, "head_referee"), self.jane.referee],
            "Invitation",
        )
        send_invitation(invitation, sender=self.john, email=False)
        url = reverse("competition-invitation", args=[competition.pk])
        self.client.force_authenticate(self.john)

        deletion.delete_account(self.jane, notify=False)
        rows = {a["user"]: a for a in self.client.get(url).data["applications"]}
        self.assertEqual(rows[self.jane.referee.pk]["name"], "Jane Roe")
        self.assertEqual(rows[self.jane.referee.pk]["account"], "deleted")
        self.assertEqual(rows[self.john.referee.pk]["account"], "active")

        deletion.anonymise(self.jane)
        rows = {a["user"]: a for a in self.client.get(url).data["applications"]}
        self.assertEqual(rows[self.jane.referee.pk]["name"], "Deleted user")

    def test_deleted_user_is_translated(self):
        self.delete_ago(self.jane, ANONYMISE_AFTER_DAYS + 1)
        anonymise_deleted_accounts()

        with translation.override("de-ch"):
            self.assertNotEqual(
                User.objects.get(pk=self.jane.pk).referee.name, "Deleted user"
            )

    def test_restore_before_anonymisation(self):
        deletion.delete_account(self.jane, notify=False)
        deletion.restore_account(self.jane)
        self.jane.refresh_from_db()
        self.assertTrue(self.jane.is_active)
        self.assertFalse(self.jane.account.deleted)


class TestHardDelete(APITestCase):
    """
    Removing a user for good removes their grades and exams with them (#104):
    Referee.user, Grade.referee and Examination.candidate all cascade.
    """

    def setUp(self):
        self.jane = make_user("jane", first_name="Jane", last_name="Roe")
        self.john = make_user("john", first_name="John", last_name="Doe")
        event = make_event("Swiss Open")
        competition = make_competition(event, self.john.referee)
        self.grade = Grade.objects.create(
            event=event,
            referee=self.jane.referee,
            grade=Decimal("8.50"),
            admin_note="Administrative note",
        )
        self.exam = Examination.objects.create(
            candidate=self.jane.referee,
            license=RefereeLicense.objects.get(name="National B"),
            date=timezone.now().date() - timedelta(days=100),
            chief_examiner=self.john.referee,
            competition=competition,
            grade=self.grade,
        )
        self.other_grade = Grade.objects.create(
            event=event, referee=self.john.referee, grade=Decimal("7.00")
        )
        # An exam the user examined stays, without its examiner.
        self.examined = Examination.objects.create(
            candidate=self.john.referee,
            license=RefereeLicense.objects.get(name="Regional"),
            date=timezone.now().date() - timedelta(days=200),
            chief_examiner=self.jane.referee,
        )

    def assert_removed_with_the_user(self):
        self.assertFalse(User.objects.filter(pk=self.jane.pk).exists())
        self.assertFalse(Grade.objects.filter(pk=self.grade.pk).exists())
        self.assertFalse(Examination.objects.filter(pk=self.exam.pk).exists())
        self.assertTrue(Grade.objects.filter(pk=self.other_grade.pk).exists())
        self.examined.refresh_from_db()
        self.assertIsNone(self.examined.chief_examiner)

    def test_delete(self):
        self.jane.delete()
        self.assert_removed_with_the_user()

    def test_delete_in_the_admin(self):
        admin = make_superuser("admin")
        self.client.force_login(admin)
        url = reverse("admin:auth_user_delete", args=[self.jane.pk])

        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # The confirmation lists the grades and exams that go too.
        self.assertContains(response, "<li>Grades: 1</li>", html=True)
        self.assertContains(response, "<li>Examinations: 1</li>", html=True)

        response = self.client.post(url, {"post": "yes"})
        self.assertEqual(response.status_code, status.HTTP_302_FOUND)
        self.assert_removed_with_the_user()
