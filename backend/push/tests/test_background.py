from unittest import mock

from django.test import TestCase
from django.test import override_settings

from accounts.tests.test_accounts import make_staff
from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Application
from push.tasks import notify_accounts_pending
from push.tasks import notify_invited
from push.tasks import notify_status_changed
from push.tests.test_notify import KEYS
from push.tests.test_notify import sent
from push.tests.test_notify import subscribe
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user

Status = Application.Status


@override_settings(**KEYS)
@mock.patch("push.tasks.webpush")
class TestNotificationsInBackground(TestCase):
    """The recipients are looked up and the messages built in a task."""

    def setUp(self):
        self.anna = make_user("anna")
        self.invitor = make_user("invitor")
        self.competition = make_competition(make_event(), self.invitor.referee)
        subscribe(self.anna)

    def test_invitation_notifies_after_commit_in_a_task(self, webpush):
        invitation = save_invitation(
            self.competition, [self.anna.referee], subject="Invitation"
        )
        with mock.patch("push.notify.notify") as notify:
            with self.captureOnCommitCallbacks(execute=False) as callbacks:
                send_invitation(invitation, email=False, sender=self.invitor)
            # Nothing is looked up or built in the request ...
            notify.assert_not_called()
            webpush.assert_not_called()
            # ... but in the task, once the transaction commits.
            for callback in callbacks:
                callback()
            notify.assert_called()

    def test_invitation_pushes_through_the_task(self, webpush):
        invitation = save_invitation(
            self.competition, [self.anna.referee], subject="Invitation"
        )
        with self.captureOnCommitCallbacks(execute=True):
            send_invitation(invitation, email=False, sender=self.invitor)
        [(endpoint, payload)] = sent(webpush)
        self.assertEqual(endpoint, "https://push.example.com/anna/device")
        self.assertEqual(payload["title"], "New invitation")

    def test_status_change_view_queues_the_task(self, webpush):
        from api.views import EventApplicationDetailView

        application = Application.objects.create(
            user=self.anna.referee, competition=self.competition, status=Status.APPLIED
        )
        serializer = mock.Mock()
        serializer.instance = application

        def save():
            application.status = Status.DECLINED
            application.save()
            return application

        serializer.save = save
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            view = EventApplicationDetailView()
            view.request = mock.Mock(user=make_user("admin"))
            view.perform_update(serializer)
        webpush.assert_not_called()
        self.assertEqual(len(callbacks), 1)
        with self.captureOnCommitCallbacks(execute=True):
            callbacks[0]()
        self.assertEqual(len(sent(webpush)), 1)

    def test_status_task_skips_the_changing_user(self, webpush):
        application = Application.objects.create(
            user=self.anna.referee, competition=self.competition, status=Status.DECLINED
        )
        self.assertEqual(notify_status_changed([application.pk], self.anna.pk), 0)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(notify_status_changed([application.pk], None), 1)

    def test_invited_task_handles_nothing(self, webpush):
        self.assertEqual(notify_invited([]), 0)

    def test_accounts_pending_task(self, webpush):
        from accounts.tests.test_accounts import make_pending

        staff = make_staff()
        subscribe(staff)
        make_pending()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(notify_accounts_pending(), 1)
