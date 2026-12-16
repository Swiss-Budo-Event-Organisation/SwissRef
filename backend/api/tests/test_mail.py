from datetime import date
from unittest import mock

from django.contrib.auth.models import Group
from django.core import mail
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.tasks import send_plain_mail
from ref_sys.tests.factories import grant
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user
from ref_sys.tests.factories import member_of
from referee.models import Examination
from referee.models import RefereeLicense


def pass_exam(user, license_name):
    Examination.create(
        user,
        license=RefereeLicense.objects.get(name=license_name),
        date=date(2025, 1, 1),
        passed=True,
    )


class MailTestCase(APITestCase):
    def setUp(self):
        self.admin = member_of("admin", "Region 1 Admin", email="admin@example.com")
        self.anna = member_of(
            "anna", "Region 1", email="anna@example.com", first_name="Anna"
        )
        self.ben = member_of("ben", "Region 1", email="ben@example.com")
        self.cleo = make_user("cleo", email="cleo@example.com")
        pass_exam(self.anna, "Regional")
        pass_exam(self.anna, "National B")
        pass_exam(self.ben, "Regional")
        self.client.force_authenticate(self.admin)

    def post(self, **data):
        data.setdefault("subject", "News")
        data.setdefault("body", "Hello")
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("mail"), data, format="json")


class MailPermissionTests(MailTestCase):
    def test_who_may_send(self):
        allowed = [
            self.admin,
            member_of("obs", "Region 1 Observer"),
            make_superuser(),
            grant(make_user("granted"), "send_email"),
        ]
        for user in allowed:
            with self.subTest(user=user.username):
                self.client.force_authenticate(user)
                options = self.client.get(reverse("mail-options"))
                self.assertTrue(options.data["can_send"])
                self.assertEqual(
                    self.client.get(reverse("mail-users")).status_code, 200
                )

    def test_others_may_not(self):
        # Being a staff member is not enough, nor is a category's member group.
        staff = make_user("commission", is_staff=True)
        for user in (self.anna, self.cleo, staff):
            with self.subTest(user=user.username):
                self.client.force_authenticate(user)
                options = self.client.get(reverse("mail-options"))
                self.assertFalse(options.data["can_send"])
                self.assertEqual(options.data["groups"], [])
                self.assertEqual(
                    self.client.get(reverse("mail-users")).status_code, 403
                )
                response = self.post(users=[self.ben.pk])
                self.assertEqual(response.status_code, 403)
        self.assertEqual(mail.outbox, [])

    def test_anonymous(self):
        self.client.force_authenticate(None)
        self.assertIn(self.client.get(reverse("mail-users")).status_code, (401, 403))
        self.assertIn(self.post(users=[self.ben.pk]).status_code, (401, 403))


class MailUsersTests(MailTestCase):
    def test_lists_users_with_their_current_license(self):
        response = self.client.get(reverse("mail-users"))

        by_id = {u["id"]: u for u in response.data}
        self.assertEqual(by_id[self.anna.pk]["license"]["name"], "National B")
        self.assertEqual(by_id[self.ben.pk]["license"]["name"], "Regional")
        self.assertIsNone(by_id[self.cleo.pk]["license"])
        self.assertEqual(set(by_id[self.anna.pk]), {"id", "name", "license"})

    def test_leaves_out_who_cannot_be_written_to(self):
        make_user("noaddress")
        hidden = make_user("hidden", email="h@example.com")
        hidden.account.hidden = True
        hidden.account.save()
        deleted = make_user("deleted", email="d@example.com")
        deleted.account.deleted = True
        deleted.account.save()
        make_user("inactive", email="i@example.com", is_active=False)

        ids = {u["id"] for u in self.client.get(reverse("mail-users")).data}

        self.assertEqual(ids, {self.admin.pk, self.anna.pk, self.ben.pk, self.cleo.pk})

    def test_filter_by_group(self):
        group = Group.objects.get(name="Region 1")
        ids = {
            u["id"]
            for u in self.client.get(reverse("mail-users"), {"groups": group.pk}).data
        }
        self.assertEqual(ids, {self.anna.pk, self.ben.pk})

    def test_filter_by_current_license(self):
        regional = RefereeLicense.objects.get(name="Regional")
        national = RefereeLicense.objects.get(name="National B")
        # Anna also passed Regional, but her current license is National B.
        ids = {
            u["id"]
            for u in self.client.get(
                reverse("mail-users"), {"licenses": regional.pk}
            ).data
        }
        self.assertEqual(ids, {self.ben.pk})
        both = self.client.get(
            reverse("mail-users"), {"licenses": f"{regional.pk},{national.pk}"}
        )
        self.assertEqual({u["id"] for u in both.data}, {self.anna.pk, self.ben.pk})

    def test_group_and_license_together(self):
        group = Group.objects.get(name="Region 1")
        national = RefereeLicense.objects.get(name="National B")
        response = self.client.get(
            reverse("mail-users"), {"groups": group.pk, "licenses": national.pk}
        )
        self.assertEqual([u["id"] for u in response.data], [self.anna.pk])

    def test_bad_ids(self):
        response = self.client.get(reverse("mail-users"), {"groups": "a"})
        self.assertEqual(response.status_code, 400)


class MailOptionsTests(MailTestCase):
    def test_groups_count_the_users_to_write_to(self):
        hidden = member_of("hidden", "Region 1", email="h@example.com")
        hidden.account.hidden = True
        hidden.account.save()
        member_of("noaddress", "Region 1")

        groups = {
            g["name"]: g["count"]
            for g in self.client.get(reverse("mail-options")).data["groups"]
        }

        self.assertEqual(groups["Region 1"], 2)
        self.assertEqual(groups["Region 1 Admin"], 1)


class SendMailTests(MailTestCase):
    def test_each_recipient_gets_their_own_mail(self):
        response = self.post(
            users=[self.anna.pk, self.ben.pk], emails=["guest@example.org"]
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data, {"recipients": 3})
        self.assertEqual(
            [m.to for m in mail.outbox],
            [["anna@example.com"], ["ben@example.com"], ["guest@example.org"]],
        )
        message = mail.outbox[0]
        self.assertEqual(message.subject, "News")
        self.assertTrue(message.body.startswith("Hello"))
        self.assertIn("admin", message.body.splitlines()[-1])
        self.assertEqual(message.reply_to, ["admin@example.com"])

    def test_nothing_is_stored_and_it_runs_in_the_background(self):
        with self.captureOnCommitCallbacks() as callbacks:
            response = self.client.post(
                reverse("mail"),
                {"subject": "S", "body": "B", "users": [self.anna.pk]},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        # Nothing is sent while the request runs.
        self.assertEqual(mail.outbox, [])
        with mock.patch.object(send_plain_mail, "delay") as delay:
            for callback in callbacks:
                callback()
        delay.assert_called_once()
        args, kwargs = delay.call_args
        self.assertEqual(args[0], "S")
        self.assertEqual(args[2], ["anna@example.com"])
        self.assertEqual(kwargs, {"reply_to": ["admin@example.com"]})

    def test_an_address_gets_one_mail(self):
        response = self.post(
            users=[self.anna.pk], emails=["ANNA@example.com", "x@example.org"]
        )

        self.assertEqual(response.data["recipients"], 2)
        self.assertEqual(len(mail.outbox), 2)

    def test_needs_a_recipient(self):
        for data in ({}, {"users": [], "emails": []}):
            with self.subTest(data=data):
                self.assertEqual(self.post(**data).status_code, 400)
        self.assertEqual(mail.outbox, [])

    def test_needs_subject_and_text(self):
        for field in ("subject", "body"):
            with self.subTest(field=field):
                response = self.post(users=[self.anna.pk], **{field: ""})
                self.assertEqual(response.status_code, 400)
        self.assertEqual(mail.outbox, [])

    def test_subject_is_one_line(self):
        response = self.post(users=[self.anna.pk], subject="Hi\nBcc: x@example.org")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(mail.outbox, [])

    def test_refuses_users_who_cannot_be_written_to(self):
        hidden = make_user("hidden", email="h@example.com")
        hidden.account.hidden = True
        hidden.account.save()
        inactive = make_user("inactive", email="i@example.com", is_active=False)
        for user in (hidden, inactive, make_user("noaddress")):
            with self.subTest(user=user.username):
                response = self.post(users=[self.anna.pk, user.pk])
                self.assertEqual(response.status_code, 400)
        self.assertEqual(mail.outbox, [])

    def test_refuses_bad_addresses(self):
        self.assertEqual(self.post(emails=["nobody"]).status_code, 400)

    def test_refuses_too_many_recipients(self):
        emails = [f"user{i}@example.org" for i in range(501)]
        self.assertEqual(self.post(emails=emails).status_code, 400)
        self.assertEqual(mail.outbox, [])

    def test_failed_address_is_tried_again_with_the_reply_address(self):
        from helper import mail as mailing

        with (
            mock.patch.object(
                mailing, "send_each", return_value=[mock.Mock(to=["a@example.org"])]
            ),
            mock.patch.object(
                send_plain_mail, "retry", side_effect=RuntimeError
            ) as retry,
        ):
            with self.assertRaises(RuntimeError):
                send_plain_mail("S", "B", ["a@example.org"], reply_to=["r@example.org"])
        self.assertEqual(
            retry.call_args.kwargs["kwargs"], {"reply_to": ["r@example.org"]}
        )
