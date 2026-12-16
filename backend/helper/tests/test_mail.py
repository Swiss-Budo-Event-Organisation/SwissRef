from unittest import mock

from celery.exceptions import Retry
from django.core import mail
from django.test import TestCase
from django.test import override_settings

from accounts.tasks import send_plain_mail
from competition.models import Application
from competition.tasks import send_accommodation_mails
from competition.tasks import send_invitation_mails
from helper import mail as mailing
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user

LOCMEM = override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"
)


def failing_for(*addresses):
    """A `send_messages` that fails for e-mails to these addresses."""

    def send(self, messages):
        sent = 0
        for message in messages:
            if set(message.to) & set(addresses):
                raise OSError("SMTP is down")
            mail.outbox.append(message)
            sent += 1
        return sent

    return send


@LOCMEM
class TestSendEach(TestCase):
    def test_one_failure_does_not_lose_the_others(self):
        messages = [
            mail.EmailMessage("S", "B", to=[address])
            for address in ("a@example.ch", "b@example.ch", "c@example.ch")
        ]
        backend = "django.core.mail.backends.locmem.EmailBackend"
        with mock.patch(f"{backend}.send_messages", failing_for("b@example.ch")):
            with self.assertLogs("helper.mail", "WARNING"):
                failed = mailing.send_each(messages)

        self.assertEqual([m.to for m in failed], [["b@example.ch"]])
        self.assertEqual(
            [m.to[0] for m in mail.outbox], ["a@example.ch", "c@example.ch"]
        )

    def test_the_wait_doubles_up_to_an_hour(self):
        self.assertEqual(
            [mailing.retry_delay(n) for n in (0, 1, 2, 6, 9)],
            [60, 120, 240, 3600, 3600],
        )


@LOCMEM
class TestPlainMailRetries(TestCase):
    backend = "django.core.mail.backends.locmem.EmailBackend"

    def test_only_the_recipients_that_failed_are_tried_again(self):
        with mock.patch(f"{self.backend}.send_messages", failing_for("b@example.ch")):
            with (
                self.assertLogs("helper.mail", "WARNING"),
                mock.patch.object(
                    send_plain_mail, "retry", side_effect=Retry()
                ) as retry,
            ):
                with self.assertRaises(Retry):
                    send_plain_mail.delay("S", "B", ["a@example.ch", "b@example.ch"])

        self.assertEqual([m.to[0] for m in mail.outbox], ["a@example.ch"])
        self.assertEqual(
            retry.call_args.kwargs["args"], ("S", "B", ["b@example.ch"], "")
        )
        self.assertEqual(retry.call_args.kwargs["countdown"], 60)

    def test_no_retry_when_everything_was_sent(self):
        with mock.patch.object(send_plain_mail, "retry") as retry:
            send_plain_mail.delay("S", "B", ["a@example.ch"])
        retry.assert_not_called()
        self.assertEqual(len(mail.outbox), 1)


@LOCMEM
class TestInvitationMailRetries(TestCase):
    backend = "django.core.mail.backends.locmem.EmailBackend"

    def setUp(self):
        from competition.invitations import save_invitation
        from competition.invitations import send_invitation

        self.invitor = make_user("invitor", email="invitor@example.ch").referee
        self.anna = make_user("anna", email="anna@example.ch").referee
        self.ben = make_user("ben", email="ben@example.ch").referee
        competition = make_competition(make_event("Open"), self.invitor)
        Application.objects.create(user=self.anna, competition=competition)
        invitation = save_invitation(
            competition, [self.anna, self.ben], "Invitation", "Text"
        )
        self.invitation = send_invitation(invitation, self.invitor.user, email=False)
        mail.outbox.clear()

    def test_the_second_try_writes_only_to_those_that_failed(self):
        with mock.patch(f"{self.backend}.send_messages", failing_for("ben@example.ch")):
            with (
                self.assertLogs("helper.mail", "WARNING"),
                mock.patch.object(
                    send_invitation_mails, "retry", side_effect=Retry()
                ) as retry,
            ):
                with self.assertRaises(Retry):
                    send_invitation_mails.delay(self.invitation.pk)
        self.assertNotIn("ben@example.ch", [m.to[0] for m in mail.outbox])
        self.assertEqual(
            retry.call_args.kwargs["args"], (self.invitation.pk, ["ben@example.ch"])
        )

        mail.outbox.clear()
        send_invitation_mails.delay(self.invitation.pk, ["ben@example.ch"])
        self.assertEqual([m.to for m in mail.outbox], [["ben@example.ch"]])

    def test_accommodation_mails_use_the_same_retry(self):
        sender = self.invitor.user
        with mock.patch(f"{self.backend}.send_messages", failing_for("ben@example.ch")):
            with (
                self.assertLogs("helper.mail", "WARNING"),
                mock.patch.object(
                    send_accommodation_mails, "retry", side_effect=Retry()
                ) as retry,
            ):
                with self.assertRaises(Retry):
                    send_accommodation_mails.delay(
                        self.invitation.competition.event_id,
                        sender.pk,
                        [],
                        ["ben@example.ch", "dan@example.ch"],
                    )
        self.assertEqual(retry.call_args.kwargs["kwargs"], {"only": ["ben@example.ch"]})
