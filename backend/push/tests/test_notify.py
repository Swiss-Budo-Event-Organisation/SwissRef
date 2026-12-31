import json
from datetime import datetime
from datetime import time
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.test import TestCase
from django.test import override_settings
from django.utils import timezone
from pywebpush import WebPushException

from accounts.models import Account
from accounts.tests.test_accounts import make_pending
from accounts.tests.test_accounts import make_staff
from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Application
from competition.models import Event
from competition.models import InvitedReferee
from push import notify
from push.models import Notification
from push.models import PushSubscription
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user

Status = Application.Status
Role = InvitedReferee.Role

KEYS = {
    "VAPID_PUBLIC_KEY": "public-key",
    "VAPID_PRIVATE_KEY": "private-key",
    "VAPID_SUBJECT": "mailto:office@example.ch",
}


def subscribe(user, name="device"):
    """
    Register a device of the user, who also chooses every kind of push
    notification: nobody gets one until they choose it.
    """
    user.notifications.add(*Notification.objects.filter(channel="push"))
    return PushSubscription.objects.create(
        user=user,
        endpoint=f"https://push.example.com/{user.username}/{name}",
        p256dh="p256dh-key",
        auth="auth-key",
    )


def unsubscribe(user, key, channel="push"):
    Notification.objects.get(key=key, channel=channel).subscribers.remove(user)


def sent(webpush) -> list[tuple[str, dict]]:
    """The endpoint and payload of every message sent."""
    return [
        (call.kwargs["subscription_info"]["endpoint"], json.loads(call.kwargs["data"]))
        for call in webpush.call_args_list
    ]


@override_settings(**KEYS)
@mock.patch("push.tasks.webpush")
class TestInvitations(TestCase):
    def setUp(self):
        self.invitor = make_user("invitor")
        self.competition = make_competition(
            make_event(name="Swiss Open"), self.invitor.referee
        )
        self.anna = make_user("anna")
        self.bert = make_user("bert")
        Application.objects.create(user=self.bert.referee, competition=self.competition)
        subscribe(self.anna)
        subscribe(self.bert)

    def send(self, referees, by=None):
        invitation = save_invitation(self.competition, referees, subject="Invitation")
        with self.captureOnCommitCallbacks(execute=True):
            send_invitation(invitation, by or self.invitor)

    def test_invited_and_declined_referees_are_told(self, webpush):
        self.send([(self.anna.referee, Role.HEAD_REFEREE)])
        messages = dict(sent(webpush))
        anna = messages["https://push.example.com/anna/device"]
        self.assertEqual(anna["title"], "New invitation")
        self.assertIn("Swiss Open", anna["body"])
        self.assertEqual(anna["url"], "/applications")
        bert = messages["https://push.example.com/bert/device"]
        self.assertEqual(bert["title"], "Application updated")
        self.assertIn("Declined", bert["body"])

    def test_every_device(self, webpush):
        subscribe(self.anna, "phone")
        self.send([self.anna.referee])
        endpoints = [endpoint for endpoint, _payload in sent(webpush)]
        self.assertIn("https://push.example.com/anna/device", endpoints)
        self.assertIn("https://push.example.com/anna/phone", endpoints)

    def test_also_when_sent_from_own_mail_program(self, webpush):
        invitation = save_invitation(
            self.competition, [self.anna.referee], subject="Invitation"
        )
        with self.captureOnCommitCallbacks(execute=True):
            send_invitation(invitation, self.invitor, email=False)
        self.assertIn("https://push.example.com/anna/device", dict(sent(webpush)))

    def test_switched_off(self, webpush):
        unsubscribe(self.anna, "invitations")
        unsubscribe(self.bert, "applications")
        self.send([self.anna.referee])
        self.assertEqual(sent(webpush), [])

    def test_in_the_language_of_the_recipient(self, webpush):
        Account.objects.filter(user=self.anna).update(language="de")
        self.send([self.anna.referee])
        anna = dict(sent(webpush))["https://push.example.com/anna/device"]
        self.assertEqual(anna["title"], "Neues Aufgebot")

    def test_inactive_users_are_not_told(self, webpush):
        self.bert.is_active = False
        self.bert.save()
        self.send([self.bert.referee])
        self.assertEqual(sent(webpush), [])

    @override_settings(VAPID_PRIVATE_KEY="")
    def test_nothing_while_push_is_off(self, webpush):
        self.send([self.anna.referee])
        webpush.assert_not_called()


@override_settings(**KEYS)
@mock.patch("push.tasks.webpush")
class TestStatusChanged(TestCase):
    def setUp(self):
        self.anna = make_user("anna")
        competition = make_competition(make_event(), make_user("invitor").referee)
        self.application = Application.objects.create(
            user=self.anna.referee, competition=competition, status=Status.DECLINED
        )
        subscribe(self.anna)

    def test_told_about_changes_of_others(self, webpush):
        with self.captureOnCommitCallbacks(execute=True):
            notify.status_changed(self.application, by=make_user("admin"))
        self.assertEqual(len(sent(webpush)), 1)

    def test_not_about_own_changes(self, webpush):
        with self.captureOnCommitCallbacks(execute=True):
            notify.status_changed(self.application, by=self.anna)
        webpush.assert_not_called()

    def test_gone_devices_are_forgotten(self, webpush):
        response = mock.Mock(status_code=410)
        webpush.side_effect = WebPushException("Gone", response=response)
        with self.captureOnCommitCallbacks(execute=True):
            notify.status_changed(self.application)
        self.assertFalse(PushSubscription.objects.exists())

    def test_other_failures_keep_the_device(self, webpush):
        response = mock.Mock(status_code=400)
        webpush.side_effect = WebPushException("Bad request", response=response)
        # The on-commit callbacks run when captureOnCommitCallbacks exits,
        # so assertLogs has to enclose it to see the warning.
        with (
            self.assertLogs("push.tasks", "WARNING") as logs,
            self.captureOnCommitCallbacks(execute=True),
        ):
            notify.status_changed(self.application)
        self.assertTrue(PushSubscription.objects.exists())
        subscription = PushSubscription.objects.get()
        self.assertEqual(
            logs.output,
            [
                f"WARNING:push.tasks:Push to subscription {subscription.pk} "
                "of anna failed (HTTP 400), keeping it: Bad request"
            ],
        )

    def test_server_errors_are_tried_again_for_those_devices(self, webpush):
        from celery.exceptions import Retry

        response = mock.Mock(status_code=503)
        webpush.side_effect = WebPushException("Unavailable", response=response)
        with self.assertRaises(Retry):
            with self.captureOnCommitCallbacks(execute=True):
                notify.status_changed(self.application)
        self.assertTrue(PushSubscription.objects.exists())


@override_settings(**KEYS)
@mock.patch("push.tasks.webpush")
class TestPendingAccounts(TestCase):
    def setUp(self):
        self.staff = make_staff()
        self.referee = make_user("anna")
        subscribe(self.staff)
        subscribe(self.referee)

    def test_approvers_are_told(self, webpush):
        make_pending()
        with self.captureOnCommitCallbacks(execute=True):
            notify.accounts_pending()
        messages = sent(webpush)
        self.assertEqual(len(messages), 1)
        endpoint, payload = messages[0]
        self.assertEqual(endpoint, "https://push.example.com/staff/device")
        self.assertEqual(payload["body"], "1 account awaits approval.")
        self.assertEqual(payload["url"], "/users/pending")

    def test_nothing_while_none_waits(self, webpush):
        with self.captureOnCommitCallbacks(execute=True):
            notify.accounts_pending()
        webpush.assert_not_called()

    def test_switched_off(self, webpush):
        unsubscribe(self.staff, "pending_accounts")
        make_pending()
        with self.captureOnCommitCallbacks(execute=True):
            notify.accounts_pending()
        webpush.assert_not_called()


@override_settings(**KEYS)
@mock.patch("push.tasks.webpush")
class TestOpenAttendance(TestCase):
    def setUp(self):
        self.anna = make_user("anna")
        self.bert = make_user("bert")
        now = timezone.now()
        self.event = make_event(
            name="Swiss Open",
            start=now - timedelta(days=7),
            end=now - timedelta(days=5),
        )
        self.competition = make_competition(
            self.event, make_user("invitor").referee, start=self.event.start
        )
        invitation = save_invitation(
            self.competition,
            [(self.anna.referee, Role.HEAD_REFEREE), self.bert.referee],
            subject="Invitation",
        )
        send_invitation(invitation, email=False)
        subscribe(self.anna)
        subscribe(self.bert)

    def remind(self, today=None):
        with self.captureOnCommitCallbacks(execute=True):
            return notify.attendance_open(today)

    def test_head_referee_is_reminded_5_days_after_the_event(self, webpush):
        self.assertEqual(self.remind(), 1)
        [(endpoint, message)] = sent(webpush)
        self.assertEqual(endpoint, "https://push.example.com/anna/device")
        self.assertEqual(message["title"], "Attendance still open")
        self.assertIn("Swiss Open", message["body"])
        self.assertEqual(
            message["url"], f"/competitions/{self.competition.pk}/attendance"
        )
        self.assertEqual(message["tag"], f"attendance-{self.competition.pk}")

    def test_only_on_that_day(self, webpush):
        today = timezone.localdate()
        self.remind(today - timedelta(days=1))
        self.remind(today + timedelta(days=1))
        webpush.assert_not_called()

    def test_an_event_without_end_ends_when_it_starts(self, webpush):
        self.event.end = None
        self.event.start = timezone.now() - timedelta(days=5)
        self.event.save()
        self.assertEqual(self.remind(), 1)

    def test_not_once_the_attendance_is_recorded(self, webpush):
        self.competition.applications.update(status=Status.PARTICIPATED)
        self.remind()
        webpush.assert_not_called()

    def test_switched_off(self, webpush):
        unsubscribe(self.anna, "attendance")
        self.remind()
        webpush.assert_not_called()

    @override_settings(VAPID_PRIVATE_KEY="")
    def test_nothing_while_push_is_off(self, webpush):
        self.assertEqual(self.remind(), 0)
        webpush.assert_not_called()

    def test_sent_daily(self, webpush):
        from django.conf import settings

        from push.tasks import remind_open_attendance

        schedule = settings.CELERY_BEAT_SCHEDULE["remind-open-attendance"]
        self.assertEqual(schedule["task"], remind_open_attendance.name)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(remind_open_attendance(), 1)


@override_settings(**KEYS)
@mock.patch("push.tasks.webpush")
class TestKinds(TestCase):
    def test_the_current_kinds_are_in_the_table(self, webpush):
        self.assertEqual(
            list(Notification.objects.values_list("key", "channel")),
            [
                (notify.INVITATIONS, "push"),
                (notify.APPLICATIONS, "push"),
                (notify.PENDING_ACCOUNTS, "push"),
                (notify.ATTENDANCE, "push"),
                (notify.WEEKLY_INVITATIONS, "push"),
                (notify.DUE_INVITATIONS, "push"),
                (notify.ATTENDANCE, "email"),
                (notify.WEEKLY_INVITATIONS, "email"),
                (notify.DUE_INVITATIONS, "email"),
                (notify.EXPENSES, "push"),
                (notify.EXPENSES_REVIEW, "push"),
                (notify.EXPENSES, "email"),
                (notify.EXPENSES_REVIEW, "email"),
                (notify.SHOP_ORDERS, "push"),
                (notify.SHOP_ORDERS, "email"),
            ],
        )

    def test_not_without_the_permission(self, webpush):
        # Subscribed (e.g. through the admin), but no longer an approver.
        anna = make_user("anna")
        subscribe(anna)
        with self.captureOnCommitCallbacks(execute=True):
            sent_to = notify.notify(
                [anna], notify.PENDING_ACCOUNTS, lambda _user: {"title": "Hello"}
            )
        self.assertEqual(sent_to, 0)
        webpush.assert_not_called()

    def test_unknown_kind(self, webpush):
        anna = make_user("anna")
        subscribe(anna)
        with self.captureOnCommitCallbacks(execute=True):
            sent_to = notify.notify([anna], "unknown", lambda _user: {"title": "Hi"})
        self.assertEqual(sent_to, 0)


def at(day, hour=10):
    """That day at that hour, local time."""
    return timezone.make_aware(datetime.combine(day, time(hour)))


def competition_on(day, name="Swiss Open", invitor=None, **event_fields):
    event = make_event(name=name, start=at(day), **event_fields)
    invitor = invitor or make_user(f"invitor-{name}-{day}".lower().replace(" ", "-"))
    return make_competition(event, invitor.referee, start=at(day))


def e_mails(user):
    user.notifications.add(*Notification.objects.filter(channel="email"))


@override_settings(**KEYS)
@mock.patch("push.tasks.webpush")
class TestWeeklyInvitations(TestCase):
    def setUp(self):
        today = timezone.localdate()
        self.monday = today - timedelta(days=today.weekday())
        self.anna = make_user("anna")
        subscribe(self.anna)

    def invite(self, day, status=Status.INVITED, **kwargs):
        competition = competition_on(day, **kwargs)
        Application.objects.create(
            user=self.anna.referee, competition=competition, status=status
        )
        return competition

    def notify(self):
        with self.captureOnCommitCallbacks(execute=True):
            return notify.weekly_invitations(self.monday)

    def test_the_competitions_of_this_week_in_one_message(self, webpush):
        self.invite(self.monday + timedelta(days=5), name="Swiss Open")
        self.invite(self.monday + timedelta(days=2), name="Zurich Cup")
        self.invite(self.monday + timedelta(days=7), name="Next Week")
        self.invite(self.monday + timedelta(days=3), Status.APPLIED, name="Applied")
        self.invite(
            self.monday + timedelta(days=4),
            name="Deleted",
            status=Event.Status.DELETED,
        )
        self.assertEqual(self.notify(), 1)
        [(_endpoint, message)] = sent(webpush)
        self.assertEqual(message["title"], "Your competitions this week")
        lines = message["body"].split("\n")
        self.assertEqual(lines[0], "You are invited to 2 competitions this week:")
        self.assertTrue(lines[1].startswith("Zurich Cup on "))
        self.assertTrue(lines[2].startswith("Swiss Open on "))
        self.assertEqual(message["url"], "/applications")

    def test_nothing_without_invitations(self, webpush):
        self.assertEqual(self.notify(), 0)
        webpush.assert_not_called()

    def test_switched_off(self, webpush):
        unsubscribe(self.anna, "weekly_invitations")
        self.invite(self.monday + timedelta(days=2))
        self.assertEqual(self.notify(), 0)

    def test_in_batches(self, webpush):
        self.invite(self.monday + timedelta(days=2))
        part = notify.batch(self.anna.pk, notify.WEEKLY_BATCHES)
        other = (part + 1) % notify.WEEKLY_BATCHES
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(notify.weekly_invitations(self.monday, other), 0)
            self.assertEqual(notify.weekly_invitations(self.monday, part), 1)

    def test_batches_differ_and_stay(self, webpush):
        parts = [notify.batch(pk, 12) for pk in range(1, 101)]
        self.assertEqual(set(parts), set(range(12)))
        self.assertEqual(parts, [notify.batch(pk, 12) for pk in range(1, 101)])

    def test_the_task_sends_the_batch_of_the_time(self, webpush):
        from push.tasks import notify_weekly_invitations

        self.invite(self.monday + timedelta(days=2))
        part = notify.batch(self.anna.pk, notify.WEEKLY_BATCHES)
        for minutes, expected in [(part * 10, 1), (part * 10 + 5, 1), (-10, 0)]:
            now = at(self.monday, 8) + timedelta(minutes=minutes)
            with (
                mock.patch("django.utils.timezone.now", return_value=now),
                self.captureOnCommitCallbacks(execute=True),
            ):
                self.assertEqual(notify_weekly_invitations(), expected)
        # Only once for the right batch, not for the other runs.
        self.assertEqual(len(sent(webpush)), 2)

    def test_scheduled_on_monday_at_8(self, webpush):
        from django.conf import settings

        entry = settings.CELERY_BEAT_SCHEDULE["notify-weekly-invitations"]
        self.assertEqual(entry["task"], "push.tasks.notify_weekly_invitations")
        self.assertEqual(entry["schedule"].hour, {8, 9})
        self.assertEqual(entry["schedule"].minute, set(range(0, 60, 10)))
        self.assertEqual(entry["schedule"].day_of_week, {1})
        self.assertEqual(notify.WEEKLY_BATCHES, 12)


@override_settings(**KEYS)
@mock.patch("push.tasks.webpush")
class TestDueInvitations(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.invitor = make_user("ines")
        subscribe(self.invitor)

    def remind(self):
        with self.captureOnCommitCallbacks(execute=True):
            return notify.invitations_due(self.today)

    def test_14_and_7_days_before(self, webpush):
        in_14 = competition_on(self.today + timedelta(days=14), invitor=self.invitor)
        competition_on(
            self.today + timedelta(days=7), name="Zurich Cup", invitor=self.invitor
        )
        competition_on(
            self.today + timedelta(days=10), name="Other", invitor=self.invitor
        )
        self.assertEqual(self.remind(), 2)
        messages = [message for _endpoint, message in sent(webpush)]
        self.assertEqual(messages[0]["title"], "Invitation not sent yet")
        self.assertIn("Swiss Open", messages[0]["body"])
        self.assertIn("starts in 14 days", messages[0]["body"])
        self.assertEqual(messages[0]["url"], f"/competitions/{in_14.pk}/invitation")
        self.assertIn("starts in 7 days", messages[1]["body"])

    def test_not_once_the_invitation_is_sent(self, webpush):
        competition = competition_on(
            self.today + timedelta(days=7), invitor=self.invitor
        )
        referee = make_user("anna").referee
        invitation = save_invitation(competition, [referee], subject="Invitation")
        send_invitation(invitation, email=False)
        self.assertEqual(self.remind(), 0)

    def test_a_draft_is_not_sent(self, webpush):
        competition = competition_on(
            self.today + timedelta(days=7), invitor=self.invitor
        )
        save_invitation(competition, [make_user("anna").referee], subject="Draft")
        self.assertEqual(self.remind(), 1)

    def test_not_for_deleted_or_archived_events(self, webpush):
        competition_on(
            self.today + timedelta(days=7),
            invitor=self.invitor,
            status=Event.Status.DELETED,
        )
        self.assertEqual(self.remind(), 0)

    def test_only_the_invitor(self, webpush):
        competition_on(self.today + timedelta(days=7))
        self.assertEqual(self.remind(), 0)


@override_settings(**KEYS, FRONTEND_URL="https://swissref.example.ch")
@mock.patch("push.tasks.webpush")
class TestEmails(TestCase):
    def setUp(self):
        today = timezone.localdate()
        self.monday = today - timedelta(days=today.weekday())
        self.anna = make_user("anna", email="anna@example.com")
        e_mails(self.anna)
        competition = competition_on(self.monday + timedelta(days=2))
        Application.objects.create(
            user=self.anna.referee, competition=competition, status=Status.INVITED
        )

    def test_weekly_invitations_by_e_mail(self, webpush):
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(notify.weekly_invitations(self.monday), 1)
        webpush.assert_not_called()
        [message] = mail.outbox
        self.assertEqual(message.to, ["anna@example.com"])
        self.assertEqual(message.subject, "Your competitions this week")
        self.assertIn("You are invited to 1 competition this week:", message.body)
        self.assertIn("- Swiss Open on ", message.body)
        self.assertIn("https://swissref.example.ch/applications", message.body)
        self.assertIn("https://swissref.example.ch/profile", message.body)
        html = message.alternatives[0][0]
        self.assertIn("<li>Swiss Open on ", html)

    def test_push_and_e_mail(self, webpush):
        subscribe(self.anna)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(notify.weekly_invitations(self.monday), 1)
        self.assertEqual(len(sent(webpush)), 1)
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(VAPID_PRIVATE_KEY="")
    def test_e_mails_also_while_push_is_off(self, webpush):
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(notify.weekly_invitations(self.monday), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_in_the_language_of_the_recipient(self, webpush):
        Account.objects.filter(user=self.anna).update(language="de")
        with self.captureOnCommitCallbacks(execute=True):
            notify.weekly_invitations(self.monday)
        self.assertEqual(mail.outbox[0].subject, "Deine Wettkämpfe diese Woche")

    def test_no_address(self, webpush):
        User = type(self.anna)
        User.objects.filter(pk=self.anna.pk).update(email="")
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(notify.weekly_invitations(self.monday), 0)
        self.assertEqual(mail.outbox, [])


@override_settings(**KEYS)
@mock.patch("push.tasks.webpush")
class TestExpenses(TestCase):
    def setUp(self):
        self.invitor = make_user("invitor")
        self.event = make_event(name="Swiss Open")
        self.competition = make_competition(self.event, self.invitor.referee)
        self.head = make_user("head")
        self.anna = make_user("anna")
        invitation = save_invitation(
            self.competition,
            [(self.head.referee, Role.HEAD_REFEREE), self.anna.referee],
            subject="Invitation",
        )
        send_invitation(invitation, self.invitor, email=False)
        for user in (self.invitor, self.head, self.anna):
            subscribe(user)

    def expense(self, user):
        from competition.models import Expense

        expense = Expense.objects.create(event=self.event, referee=user.referee)
        expense.event = self.event
        return expense

    def test_referee_is_asked_to_confirm(self, webpush):
        expense = self.expense(self.anna)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(notify.expenses_requested([expense]), 1)
        ((endpoint, message),) = sent(webpush)
        self.assertEqual(endpoint, "https://push.example.com/anna/device")
        self.assertEqual(message["title"], "Please confirm your expenses")
        self.assertIn("Swiss Open", message["body"])
        self.assertEqual(message["url"], f"/events/{self.event.pk}/expenses")

    def test_only_when_chosen(self, webpush):
        unsubscribe(self.anna, "expenses")
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(notify.expenses_requested([self.expense(self.anna)]), 0)
        self.assertEqual(sent(webpush), [])

    def test_managers_hear_of_a_change(self, webpush):
        expense = self.expense(self.anna)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(notify.expenses_changed(expense), 2)
        endpoints = {endpoint for endpoint, _message in sent(webpush)}
        self.assertEqual(
            endpoints,
            {
                "https://push.example.com/invitor/device",
                "https://push.example.com/head/device",
            },
        )
        message = sent(webpush)[0][1]
        self.assertIn("anna", message["body"])
        self.assertEqual(message["url"], f"/events/{self.event.pk}/details")

    def test_request_through_the_api_notifies(self, webpush):
        from django.urls import reverse
        from rest_framework.test import APIClient

        from competition.models import Expense

        Expense.objects.create(event=self.event, referee=self.anna.referee)
        client = APIClient()
        client.force_authenticate(self.invitor)
        with self.captureOnCommitCallbacks(execute=True):
            response = client.post(
                reverse("event-expenses-request", args=[self.event.pk]),
                {"all": True},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            [endpoint for endpoint, _message in sent(webpush)],
            ["https://push.example.com/anna/device"],
        )

    def test_the_request_is_handed_to_celery(self, webpush):
        from django.urls import reverse
        from rest_framework.test import APIClient

        from competition.models import Expense

        Expense.objects.create(event=self.event, referee=self.anna.referee)
        client = APIClient()
        client.force_authenticate(self.invitor)
        with (
            mock.patch("push.tasks.notify_expenses_requested.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            client.post(
                reverse("event-expenses-request", args=[self.event.pk]),
                {"all": True},
                format="json",
            )
        delay.assert_called_once()
        # Nothing was written or sent in the request itself.
        self.assertEqual(sent(webpush), [])
