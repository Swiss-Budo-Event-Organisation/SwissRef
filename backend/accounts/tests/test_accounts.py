import time
from datetime import date
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import PENDING_DAYS
from accounts.models import UNCONFIRMED_HOURS
from accounts.models import Account
from accounts.models import pending_users
from accounts.models import unconfirmed_registrations
from accounts.tasks import delete_expired_registrations
from accounts.tasks import send_pending_digest
from accounts.tokens import make_token
from api.tests.helpers import guard_fields
from api.tests.helpers import login_data
from ref_sys.tests.factories import grant
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import RefereeLicense

PASSWORD = "s3cret-Pa55word"


def registration(**data):
    return {
        "username": "newbie",
        "email": "newbie@example.com",
        "first_name": "Nina",
        "last_name": "Newbie",
        "password": PASSWORD,
        "password_repeat": PASSWORD,
        **guard_fields("register"),
        **data,
    }


def make_staff(username="staff", notifications=Account.Notifications.NEVER):
    """A staff member who may approve accounts."""
    user = make_user(username, email=f"{username}@example.com", is_staff=True)
    user.account.approval_notifications = notifications
    user.account.save()
    return grant(user, "approve_account")


def make_pending(username="newbie", days_ago=0, hours_ago=0, confirmed=True):
    """A registration; once confirmed, it waits for approval."""
    user = make_user(
        username,
        email=f"{username}@example.com",
        first_name="Nina",
        last_name="Newbie",
        is_active=False,
    )
    if confirmed:
        user.account.confirmed_email = user.email
        user.account.save()
    if days_ago or hours_ago:
        User.objects.filter(pk=user.pk).update(
            date_joined=timezone.now() - timedelta(days=days_ago, hours=hours_ago)
        )
        user.refresh_from_db()
    return user


class TestRegister(APITestCase):
    def register(self, **data):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                reverse("user-register"), registration(**data), format="json"
            )

    def confirm(self, token):
        self.client.force_authenticate(None)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                reverse("confirm-email"), {"token": token}, format="json"
            )

    def link_token(self, message):
        link = next(
            line for line in message.body.splitlines() if "confirm-email" in line
        )
        self.assertTrue(link.startswith("http://frontend.test/confirm-email?token="))
        return link.split("token=", 1)[1]

    def test_address_of_an_account_gets_the_same_answer(self):
        make_user("jane", email="jane@example.com")
        new = self.register()
        mail.outbox.clear()

        taken = self.register(username="other", email="Jane@Example.com")

        self.assertEqual(taken.status_code, status.HTTP_201_CREATED, taken.data)
        self.assertEqual(taken.data, new.data)
        self.assertFalse(User.objects.filter(username="other").exists())

    def test_owner_of_the_address_is_told_by_e_mail(self):
        make_user("jane", email="jane@example.com")
        mail.outbox.clear()

        self.register(username="other", email="jane@example.com")

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["jane@example.com"])
        self.assertIn("jane", message.body)
        self.assertIn("http://frontend.test/login", message.body)
        self.assertNotIn("confirm-email", message.body)

    def test_pending_registration_is_not_written_to(self):
        pending = make_user("pending", email="pending@example.com", is_active=False)
        pending.account.confirmed_email = pending.email
        pending.account.save()
        mail.outbox.clear()

        response = self.register(username="other", email="pending@example.com")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(mail.outbox, [])

    def test_account_waits_for_confirmation(self):
        response = self.register()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        user = User.objects.get(username="newbie")
        self.assertFalse(user.is_active)
        self.assertEqual(user.email, "newbie@example.com")
        self.assertEqual(user.get_full_name(), "Nina Newbie")
        self.assertTrue(user.account.is_pending)
        self.assertFalse(user.account.onboarded)
        self.assertFalse(user.account.email_confirmed)
        self.assertEqual(list(pending_users()), [])
        self.assertEqual(list(unconfirmed_registrations()), [user])

    def test_user_gets_a_confirmation_link(self):
        self.register()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["newbie@example.com"])
        self.assertIn("confirm your registration", message.subject)
        self.assertIn("Nina Newbie", message.body)
        self.assertIn("valid for one hour", message.body)
        self.link_token(message)

    def test_confirmed_registration_waits_for_approval(self):
        make_staff("now", Account.Notifications.IMMEDIATE)
        self.register()
        token = self.link_token(mail.outbox[0])
        mail.outbox.clear()

        response = self.confirm(token)

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(response.data["registration"])
        user = User.objects.get(username="newbie")
        self.assertTrue(user.account.email_confirmed)
        self.assertFalse(user.is_active)
        self.assertEqual(list(pending_users()), [user])
        self.assertEqual([m.to for m in mail.outbox], [["now@example.com"]])

    def test_confirming_twice_tells_staff_once(self):
        make_staff("now", Account.Notifications.IMMEDIATE)
        self.register()
        token = self.link_token(mail.outbox[0])
        self.confirm(token)
        mail.outbox.clear()

        response = self.confirm(token)

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(mail.outbox, [])

    def test_confirmation_link_expires(self):
        self.register()
        token = self.link_token(mail.outbox[0])
        later = time.time() + (UNCONFIRMED_HOURS + 1) * 3600
        with mock.patch("django.core.signing.time.time", return_value=later):
            response = self.confirm(token)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(list(pending_users()), [])

    def test_confirmation_link_is_not_an_email_confirmation(self):
        """The link of a registration does not confirm an active user."""
        self.register()
        token = self.link_token(mail.outbox[0])
        User.objects.filter(username="newbie").update(is_active=True)
        Account.objects.filter(user__username="newbie").update(approved=timezone.now())
        response = self.confirm(token)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_registering_again_replaces_an_unconfirmed_registration(self):
        make_pending("newbie", confirmed=False)
        response = self.register()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(User.objects.filter(username="newbie").count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_confirmed_registration_keeps_its_username(self):
        make_pending("newbie")
        response = self.register(email="other@example.com")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)

    def test_username_is_case_insensitive(self):
        make_user("NewBie")
        response = self.register()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)

    def test_cannot_log_in_before_approval(self):
        self.register()
        response = self.client.post(
            "/_allauth/app/v1/auth/login",
            login_data("newbie", PASSWORD),
            format="json",
        )
        self.assertNotEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("access_token", response.json().get("meta", {}))

    def test_passwords_must_match(self):
        response = self.register(password_repeat="other-Pa55word")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password_repeat", response.data)
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_password_is_validated(self):
        response = self.register(password="12345678", password_repeat="12345678")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)

    def test_required_fields(self):
        for field in ("email", "first_name", "last_name"):
            with self.subTest(field=field):
                response = self.register(**{field: ""})
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(field, response.data)

    def test_email_in_use_is_not_an_error(self):
        make_user("jane", email="Newbie@Example.com")
        response = self.register()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_no_staff_fields(self):
        self.register(is_staff=True, is_active=True)
        user = User.objects.get(username="newbie")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_active)

    def test_staff_hear_nothing_before_confirmation(self):
        make_staff("now", Account.Notifications.IMMEDIATE)
        self.register()
        self.assertEqual([m.to for m in mail.outbox], [["newbie@example.com"]])

    def test_subscribed_staff_get_only_the_count(self):
        make_staff("now", Account.Notifications.IMMEDIATE)
        make_staff("daily", Account.Notifications.DAILY)
        make_staff("never")
        make_pending("earlier")
        make_pending("unconfirmed", confirmed=False)

        self.register()
        self.confirm(self.link_token(mail.outbox[0]))

        to_staff = [m for m in mail.outbox if m.to != ["newbie@example.com"]]
        self.assertEqual([m.to for m in to_staff], [["now@example.com"]])
        body = to_staff[0].body
        self.assertIn("2 accounts are awaiting approval", body)
        self.assertIn("http://frontend.test/users/pending", body)
        for private in ("Nina", "Newbie", "newbie", "earlier", "@example.com"):
            self.assertNotIn(private, body)


class TestPendingList(APITestCase):
    def setUp(self):
        self.pending = make_pending()
        self.client.force_authenticate(make_staff())

    def test_staff_list_pending_accounts(self):
        make_user("active")
        response = self.client.get(reverse("pending-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([u["username"] for u in response.data], ["newbie"])
        entry = response.data[0]
        self.assertEqual(entry["email"], "newbie@example.com")
        self.assertEqual(entry["first_name"], "Nina")
        self.assertIn("expires", entry)

    def test_others_may_not(self):
        self.client.force_authenticate(make_user("john"))
        for method, url in [
            ("get", reverse("pending-list")),
            ("delete", reverse("pending-detail", args=[self.pending.pk])),
            ("post", reverse("pending-approve", args=[self.pending.pk])),
            ("get", reverse("group-list")),
        ]:
            with self.subTest(url=url):
                response = getattr(self.client, method)(url)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_status_alone_is_not_enough(self):
        self.client.force_authenticate(make_user("boss", is_staff=True))
        response = self.client.get(reverse("pending-list"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_approve_permission_without_staff_status(self):
        approver = grant(make_user("approver"), "approve_account")
        self.client.force_authenticate(approver)
        self.assertEqual(
            self.client.get(reverse("pending-list")).status_code, status.HTTP_200_OK
        )
        self.assertEqual(
            self.client.get(reverse("group-list")).status_code, status.HTTP_200_OK
        )

    def test_view_permission_only_sees(self):
        self.client.force_authenticate(grant(make_user("viewer"), "view_account"))
        response = self.client.get(reverse("pending-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([u["username"] for u in response.data], ["newbie"])
        for method, url in [
            ("delete", reverse("pending-detail", args=[self.pending.pk])),
            ("post", reverse("pending-approve", args=[self.pending.pk])),
            ("get", reverse("group-list")),
        ]:
            with self.subTest(url=url):
                response = getattr(self.client, method)(url)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_approvers_may_not_edit_profiles(self):
        approver = grant(make_user("approver"), "approve_account")
        other = make_user("other", first_name="Olga")
        self.client.force_authenticate(approver)
        url = reverse("user", args=[other.pk])
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)
        response = self.client.patch(url, {"first_name": "X"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        other.refresh_from_db()
        self.assertEqual(other.first_name, "Olga")

    def test_delete_pending_account(self):
        response = self.client.delete(reverse("pending-detail", args=[self.pending.pk]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(User.objects.filter(pk=self.pending.pk).exists())

    def test_only_pending_accounts_can_be_deleted(self):
        active = make_user("active")
        response = self.client.delete(reverse("pending-detail", args=[active.pk]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(User.objects.filter(pk=active.pk).exists())

    def test_deactivated_account_is_not_pending(self):
        former = make_user("former")
        former.is_active = False
        former.save()
        self.assertNotIn(former, pending_users())

    def test_groups(self):
        response = self.client.get(reverse("group-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), Group.objects.count())
        self.assertEqual(set(response.data[0]), {"id", "name"})


class TestApproval(APITestCase):
    def setUp(self):
        self.pending = make_pending()
        self.staff = make_staff()
        self.client.force_authenticate(self.staff)

    def approve(self, data=None, user=None):
        url = reverse("pending-approve", args=[(user or self.pending).pk])
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(url, data or {}, format="json")

    def test_approve_with_groups_and_examinations(self):
        group = Group.objects.first()
        regional = RefereeLicense.objects.get(name="Regional")
        response = self.approve(
            {
                "groups": [group.pk],
                "examinations": [{"license": regional.pk, "date": "2020-05-01"}],
            }
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.pending.refresh_from_db()
        self.assertTrue(self.pending.is_active)
        self.assertFalse(self.pending.account.is_pending)
        self.assertEqual(self.pending.account.approved_by, self.staff)
        self.assertIn(group, self.pending.groups.all())
        exam = Examination.objects.get(candidate__user=self.pending)
        self.assertEqual(exam.license, regional)
        self.assertEqual(exam.date, date(2020, 5, 1))
        self.assertTrue(exam.passed)
        self.assertIsNone(exam.grade)

    def test_approval_email_links_to_the_login(self):
        """The address was confirmed before the registration was approved."""
        self.approve()

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["newbie@example.com"])
        self.assertIn("http://frontend.test/login", message.body)
        self.assertNotIn("confirm-email", message.body)

        self.client.force_authenticate(None)
        response = self.client.post(
            "/_allauth/app/v1/auth/login",
            login_data("newbie", PASSWORD),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_invalid_examination_rolls_back(self):
        response = self.approve({"examinations": [{"license": 9999, "date": "x"}]})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.pending.refresh_from_db()
        self.assertFalse(self.pending.is_active)
        self.assertEqual(mail.outbox, [])

    def test_only_pending_accounts(self):
        response = self.approve(user=make_user("active"))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class TestEmailConfirmation(APITestCase):
    def setUp(self):
        self.user = make_user("john", email="john@example.com")

    def confirm(self, token):
        return self.client.post(
            reverse("confirm-email"), {"token": token}, format="json"
        )

    def test_confirm(self):
        response = self.confirm(make_token(self.user))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.account.email_confirmed)

    def test_bad_tokens(self):
        token = make_token(self.user)
        with mock.patch("accounts.tokens.CONFIRMATION_MAX_AGE", timedelta(seconds=-1)):
            self.assertEqual(self.confirm(token).status_code, 400)
        self.assertEqual(self.confirm(token + "x").status_code, 400)
        self.user.email = "new@example.com"
        self.user.save()
        self.assertEqual(self.confirm(token).status_code, 400)
        self.user.refresh_from_db()
        self.assertFalse(self.user.account.email_confirmed)

    def test_inactive_user(self):
        token = make_token(self.user)
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.confirm(token).status_code, 400)

    def test_changed_address_is_unconfirmed(self):
        """An unconfirmed address is replaced at once (see test_email_change)."""
        self.client.force_authenticate(self.user)
        url = reverse("user", args=[self.user.pk])

        response = self.client.patch(url, {"email": "new@example.com"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["email"], "new@example.com")
        self.assertFalse(response.data["account"]["email_confirmed"])

    def test_email_must_be_unused_on_change(self):
        make_user("jane", email="jane@example.com")
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            reverse("user", args=[self.user.pk]),
            {"email": "JANE@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_send_confirmation(self):
        self.client.force_authenticate(self.user)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("confirm-email-send"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("confirm-email?token=", mail.outbox[0].body)

        self.confirm(make_token(self.user))
        mail.outbox.clear()
        response = self.client.post(reverse("confirm-email-send"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(mail.outbox, [])


class TestProfileState(APITestCase):
    def setUp(self):
        self.user = make_user("john")
        self.user.account.onboarded = False
        self.user.account.save()
        self.client.force_authenticate(self.user)
        self.url = reverse("user", args=[self.user.pk])

    def test_state_in_profile(self):
        account = self.client.get(self.url).data["account"]
        self.assertEqual(
            account,
            {
                "onboarded": False,
                "email_confirmed": False,
                "pending_email": "",
                "approval_notifications": "never",
                "language": "",
                "theme": "",
            },
        )

    def test_language(self):
        response = self.client.patch(
            self.url, {"account": {"language": "fr"}}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["account"]["language"], "fr")
        self.user.account.refresh_from_db()
        self.assertEqual(self.user.account.language, "fr")

        response = self.client.patch(
            self.url, {"account": {"language": "it"}}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("language", response.data["account"])

    def test_theme(self):
        response = self.client.patch(
            self.url, {"account": {"theme": "dark"}}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["account"]["theme"], "dark")
        self.user.account.refresh_from_db()
        self.assertEqual(self.user.account.theme, "dark")

        response = self.client.patch(
            self.url, {"account": {"theme": "blue"}}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("theme", response.data["account"])

    def test_email_confirmed_is_read_only(self):
        response = self.client.patch(
            self.url, {"account": {"email_confirmed": True}}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["account"]["email_confirmed"])

    def test_new_user_gets_account_and_referee_profile(self):
        user = make_user("jane")
        self.assertIsNotNone(user.account)
        self.assertIsNotNone(user.referee)

    def test_onboarding_needs_name(self):
        response = self.client.patch(
            self.url, {"account": {"onboarded": True}}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("first_name", response.data)

        response = self.client.patch(
            self.url,
            {
                "first_name": "John",
                "last_name": "Doe",
                "account": {"onboarded": True},
                "referee": {"phone": "031 000 00 00", "share_phone": True},
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.account.onboarded)
        self.assertEqual(self.user.referee.phone, "031 000 00 00")

    def test_optional_fields_may_be_empty(self):
        # What the onboarding form sends when only the name is filled in.
        response = self.client.patch(
            self.url,
            {
                "first_name": "John",
                "last_name": "Doe",
                "account": {"onboarded": True},
                "referee": {
                    "phone": "",
                    "mobile": "",
                    "dob": None,
                    "iban": "",
                    "share_email": False,
                    "share_phone": False,
                    "share_mobile": False,
                    "share_dob": False,
                },
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.account.onboarded)
        self.assertEqual(self.user.referee.phone, "")

    def test_only_staff_subscribe(self):
        response = self.client.patch(
            self.url, {"account": {"approval_notifications": "daily"}}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("approval_notifications", response.data["account"])

        staff = make_staff()
        self.client.force_authenticate(staff)
        response = self.client.patch(
            reverse("user", args=[staff.pk]),
            {"account": {"approval_notifications": "weekly"}},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        staff.refresh_from_db()
        self.assertEqual(staff.account.approval_notifications, "weekly")

    def test_viewers_may_not_subscribe(self):
        viewer = grant(self.user, "view_account")
        self.client.force_authenticate(viewer)
        response = self.client.patch(
            self.url, {"account": {"approval_notifications": "daily"}}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class TestScheduledTasks(TestCase):
    def test_digest(self):
        make_staff("daily", Account.Notifications.DAILY)
        make_staff("weekly", Account.Notifications.WEEKLY)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(send_pending_digest("daily"), 0)
        self.assertEqual(mail.outbox, [])

        make_pending()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(send_pending_digest("daily"), 1)
        self.assertEqual([m.to for m in mail.outbox], [["daily@example.com"]])
        self.assertIn("1 account is awaiting approval", mail.outbox[0].body)
        self.assertNotIn("Nina", mail.outbox[0].body)

    def test_digest_goes_to_approvers_only(self):
        make_pending()
        # Staff status alone doesn't count; the approve permission does,
        # also by a group.
        boss = make_user("boss", email="boss@example.com", is_staff=True)
        group = Group.objects.create(name="Approvers")
        group.permissions.add(Permission.objects.get(codename="approve_account"))
        member = make_user("member", email="member@example.com")
        member.groups.add(group)
        for user in (boss, member):
            user.account.approval_notifications = Account.Notifications.DAILY
            user.account.save()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(send_pending_digest("daily"), 1)
        self.assertEqual([m.to for m in mail.outbox], [["member@example.com"]])

    def test_inactive_staff_get_no_digest(self):
        member = make_staff("daily", Account.Notifications.DAILY)
        member.is_active = False
        member.save()
        make_pending()
        self.assertEqual(send_pending_digest("daily"), 0)

    def test_delete_expired_registrations(self):
        old = make_pending("old", days_ago=PENDING_DAYS + 1)
        recent = make_pending("recent", days_ago=PENDING_DAYS - 1)
        unconfirmed = make_pending(
            "unconfirmed", hours_ago=UNCONFIRMED_HOURS + 1, confirmed=False
        )
        just_registered = make_pending(
            "just", hours_ago=UNCONFIRMED_HOURS - 1, confirmed=False
        )
        approved_long_ago = make_user("member")
        User.objects.filter(pk=approved_long_ago.pk).update(
            date_joined=timezone.now() - timedelta(days=400)
        )

        self.assertEqual(delete_expired_registrations(), 2)

        remaining = set(User.objects.values_list("pk", flat=True))
        self.assertNotIn(old.pk, remaining)
        self.assertNotIn(unconfirmed.pk, remaining)
        self.assertIn(recent.pk, remaining)
        self.assertIn(just_registered.pk, remaining)
        self.assertIn(approved_long_ago.pk, remaining)

    def test_schedule(self):
        from django.conf import settings

        from ref_sys.celery import app

        tasks = {entry["task"] for entry in settings.CELERY_BEAT_SCHEDULE.values()}
        self.assertEqual(
            tasks,
            {
                "accounts.tasks.send_pending_digest",
                "accounts.tasks.delete_expired_registrations",
                "accounts.tasks.delete_expired_email_changes",
                "accounts.tasks.clear_expired_sessions",
                "accounts.tasks.anonymise_deleted_accounts",
                "competition.tasks.archive_past_events",
                "competition.tasks.prune_deleted",
                "push.tasks.remind_open_attendance",
                "push.tasks.remind_due_invitations",
                "push.tasks.notify_weekly_invitations",
                "calendars.tasks.rebuild_changed_feeds",
            },
        )
        # Load the tasks modules of every app, as a worker does on start.
        app.loader.import_default_modules()
        for task in tasks:
            self.assertIn(task, app.tasks)


class TestAccountSignal(TestCase):
    def test_active_users_count_as_approved(self):
        user = make_user("john")
        self.assertIsNotNone(user.account.approved)
        self.assertTrue(user.account.onboarded)
        self.assertFalse(user.account.is_pending)

    def test_inactive_users_are_pending(self):
        user = make_pending()
        self.assertTrue(user.account.is_pending)
        self.assertFalse(user.account.onboarded)
