"""
Notifications by push, to the devices users turned them on for (see
push.models.PushSubscription), and some also by e-mail.

Users choose in their profile which kinds they get on which channel
(push.models.Notification, found here by its key):

- invitations: an invitation to a competition was sent to them;
- applications: someone else changed the status of their application;
- pending accounts: a registration now awaits approval, for those who may
  approve accounts;
- attendance: the attendance at a competition they are the head referee of
  is still open some days after the event (see attendance_open, sent daily
  by push.tasks.remind_open_attendance).

- weekly invitations: on Monday morning, the competitions of the week they
  are invited to (see weekly_invitations);
- expenses: the head referee asked the referee to confirm their expenses
  (see expenses_requested);
- expenses review: a referee changed their expenses, which the head referee
  or invitor then confirms (see expenses_changed);
- shop orders: an order was placed in the shop, for those who process them;
- due invitations: for invitors, a competition 14 or 7 days ahead whose
  invitation is not sent yet (see invitations_due).

Each message is written in the language of its recipient and goes out once
the changes are saved. No push notification is sent while push is off, i.e.
the VAPID settings are empty; e-mails are sent anyway.
"""

import zlib
from collections import defaultdict
from collections.abc import Callable
from collections.abc import Iterable
from datetime import date
from datetime import datetime
from datetime import time
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Exists
from django.db.models import OuterRef
from django.template.loader import render_to_string
from django.utils import formats
from django.utils import timezone
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from accounts.models import pending_users
from accounts.models import user_language
from accounts.permissions import approvers
from accounts.users import display_name
from competition.invitations import with_head_referee_user
from competition.models import Application
from competition.models import Competition
from competition.models import Event
from competition.models import Expense
from competition.models import Invitation
from competition.past_events import with_attendance_state
from push.models import Notification
from push.models import PushSubscription

# The keys of the kinds of notification (see push.models.Notification).
INVITATIONS = "invitations"
APPLICATIONS = "applications"
PENDING_ACCOUNTS = "pending_accounts"
ATTENDANCE = "attendance"
WEEKLY_INVITATIONS = "weekly_invitations"
DUE_INVITATIONS = "due_invitations"
EXPENSES = "expenses"
EXPENSES_REVIEW = "expenses_review"
SHOP_ORDERS = "shop_orders"

# Where a notification leads to in the frontend.
APPLICATIONS_URL = "/applications"
PENDING_ACCOUNTS_URL = "/users/pending"
ATTENDANCE_URL = "/competitions/{pk}/attendance"
INVITATION_URL = "/competitions/{pk}/invitation"
EXPENSES_URL = "/events/{pk}/expenses"
EXPENSE_SHEET_URL = "/events/{pk}/details"
SHOP_ORDERS_URL = "/shop/process"

# How many days after the event head referees are reminded of open
# attendance.
ATTENDANCE_REMINDER_DAYS = 5

# How many days before a competition invitors are reminded of an invitation
# not sent yet.
INVITATION_REMINDER_DAYS = (14, 7)

# The weekly notifications go out in this many batches, one every 10
# minutes from 8 to 10 o'clock (see the beat schedule), so that they don't
# all go out at once. Each user always falls into the same batch.
WEEKLY_BATCHES = 12


def enabled() -> bool:
    """Whether the server has the keys to send push notifications."""
    return bool(
        settings.VAPID_PUBLIC_KEY
        and settings.VAPID_PRIVATE_KEY
        and settings.VAPID_SUBJECT
    )


def _subscribers(kind: Notification, candidates: dict[int, User]) -> dict[int, User]:
    """The candidates who subscribed to the kind and may get it."""
    subscribed = set(
        kind.subscribers.filter(pk__in=candidates).values_list("pk", flat=True)
    )
    return {
        pk: user
        for pk, user in candidates.items()
        if pk in subscribed and user.is_active and kind.allowed(user)
    }


def batch(user_id: int, batches: int) -> int:
    """The batch, below `batches`, a user's notifications go out with."""
    return zlib.crc32(str(user_id).encode()) % batches


def notify(
    users: Iterable[User],
    key: str,
    message: Callable[[User], dict],
) -> int:
    """Queue a notification to the users who chose it.

    The notification is of the kind with this key. It goes to the given users
    who subscribed to it (and may get it): by push to each of their devices,
    and by e-mail to those who chose the e-mail version of the kind.

    Args:
        users: The candidates. None entries are skipped.
        key: The key of the kind of notification.
        message: Function that returns the title, body and url of a user's
            notification, and may give the body's `lines`. It is called in
            the user's language.

    Returns:
        The number of users notified.
    """
    candidates = {user.pk: user for user in users if user is not None}
    notified = set()
    kinds = {
        kind.channel: kind
        for kind in Notification.objects.filter(key=key)
        if kind.channel == Notification.Channel.EMAIL or enabled()
    }
    if push_kind := kinds.get(Notification.Channel.PUSH):
        recipients = _subscribers(push_kind, candidates)
        devices = defaultdict(list)
        for pk, user_id in PushSubscription.objects.filter(
            user__in=recipients
        ).values_list("pk", "user_id"):
            devices[user_id].append(pk)
        for user_id, subscriptions in devices.items():
            user = recipients[user_id]
            with translation.override(user_language(user)):
                content = message(user)
                lines = [str(line) for line in content.pop("lines", [])]
                payload = {name: str(value) for name, value in content.items()}
            if lines:
                payload["body"] = "\n".join([payload.get("body", ""), *lines]).strip()
            payload.setdefault("tag", key)
            _queue_push(subscriptions, payload)
            notified.add(user_id)
    if email_kind := kinds.get(Notification.Channel.EMAIL):
        for user in _subscribers(email_kind, candidates).values():
            if user.email:
                _queue_email(user, message)
                notified.add(user.pk)
    return len(notified)


def _queue_push(subscriptions: list[int], payload: dict) -> None:
    """Queue the sending of a push notification once the transaction commits.

    Args:
        subscriptions: The ids of the subscriptions to send to.
        payload: The notification as the service worker gets it.
    """
    from push.tasks import send_push

    transaction.on_commit(lambda: send_push.delay(subscriptions, payload))


def _queue_email(user: User, message: Callable[[User], dict]) -> None:
    """The notification as an e-mail, with the link to its page."""
    from accounts.tasks import send_plain_mail

    with translation.override(user_language(user)):
        content = message(user)
        context = {
            "body": str(content.get("body", "")),
            "lines": [str(line) for line in content.get("lines", [])],
            "url": f"{settings.FRONTEND_URL}{content.get('url', '')}",
            "profile_url": f"{settings.FRONTEND_URL}/profile",
        }
        subject = str(content["title"])
        text = render_to_string("push/notification.txt", context)
        html = render_to_string(
            "push/notification.html",
            {**context, "frontend_url": settings.FRONTEND_URL},
        )
    address = user.email
    transaction.on_commit(
        lambda: send_plain_mail.delay(subject, text, [address], html=html)
    )


def _when(competition: Competition) -> str:
    """Format the start of the competition as a short local date.

    Args:
        competition: The competition.

    Returns:
        The date in the active language.
    """
    return formats.date_format(
        timezone.localtime(competition.start), "SHORT_DATE_FORMAT"
    )


def invited(applications: Iterable[Application]) -> int:
    """The referees of these applications were sent an invitation.

    The referees of a competition are notified together, so the queries do
    not depend on their number.
    """
    by_competition: dict[int, list[Application]] = defaultdict(list)
    for application in applications:
        by_competition[application.competition_id].append(application)

    def message(competition: Competition) -> Callable[[User], dict]:
        def build(_user: User) -> dict:
            return {
                "title": _("New invitation"),
                "body": _("You are invited to %(event)s on %(date)s.")
                % {"event": competition.event.name, "date": _when(competition)},
                "url": APPLICATIONS_URL,
                "tag": f"invitation-{competition.pk}",
            }

        return build

    return sum(
        notify(
            [application.user.user for application in group],
            INVITATIONS,
            message(group[0].competition),
        )
        for group in by_competition.values()
    )


def status_changed(application: Application, by: User | None = None) -> int:
    """Tell the referee that the status of their application changed.

    Referees are not told about the changes they make themselves.

    Args:
        application: The application that changed.
        by: The user who changed it.

    Returns:
        The number of users notified.
    """
    return status_changed_all([application], by)


def _status_message(by_user: dict[int, Application]) -> Callable[[User], dict]:
    """Make the message that tells each user about their application."""

    def message(user: User) -> dict:
        application = by_user[user.pk]
        competition = application.competition
        return {
            "title": _("Application updated"),
            "body": _("%(event)s on %(date)s: %(status)s")
            % {
                "event": competition.event.name,
                "date": _when(competition),
                "status": application.get_status_display(),
            },
            "url": APPLICATIONS_URL,
            "tag": f"application-{application.pk}",
        }

    return message


def status_changed_all(
    applications: Iterable[Application], by: User | None = None
) -> int:
    """Tell the referees that the status of their applications changed.

    Like `status_changed` for each application, with the same queries for any
    number of them.

    Args:
        applications: The applications that changed.
        by: The user who changed them.

    Returns:
        The number of users notified.
    """
    notified = 0
    # A referee with several changed applications is told about each in turn.
    pending = list(applications)
    while pending:
        current: dict[int, Application] = {}
        later = []
        for application in pending:
            user = application.user.user
            if by is not None and by.pk == user.pk:
                continue
            if user.pk in current:
                later.append(application)
            else:
                current[user.pk] = application
        pending = later

        notified += notify(
            [application.user.user for application in current.values()],
            APPLICATIONS,
            _status_message(current),
        )
    return notified


def accounts_pending() -> int:
    """A registration was confirmed and now awaits approval."""
    count = pending_users().count()
    if count == 0:
        return 0

    def message(_user: User) -> dict:
        return {
            "title": _("Accounts awaiting approval"),
            "body": ngettext(
                "%(count)d account awaits approval.",
                "%(count)d accounts await approval.",
                count,
            )
            % {"count": count},
            "url": PENDING_ACCOUNTS_URL,
        }

    return notify(approvers(), PENDING_ACCOUNTS, message)


def attendance_open(today: date | None = None) -> int:
    """Remind head referees of competitions whose attendance is still open.

    The competitions are those whose event ended ATTENDANCE_REMINDER_DAYS
    days ago and whose attendance is still open. Each is reminded once, on
    that day; an event without an end ends on the day it starts.

    Args:
        today: The date in the local time zone. Defaults to today.

    Returns:
        The number of reminders.
    """
    today = today or timezone.localdate()
    ended = today - timedelta(days=ATTENDANCE_REMINDER_DAYS)
    competitions = (
        with_attendance_state(
            Competition.objects.filter(
                start__lte=timezone.now(), event__status__gte=Event.Status.ACTIVE
            ).select_related("event")
        )
        .filter(open_attendance__gt=0, head_referee_user__isnull=False)
        .order_by("start", "pk")
    )
    users = {
        user.pk: user
        for user in User.objects.filter(
            pk__in=[c.head_referee_user for c in competitions]
        ).select_related("account")
    }
    count = 0
    for competition in competitions:
        event = competition.event
        if timezone.localdate(event.end or event.start) != ended:
            continue

        def message(_user: User, competition: Competition = competition) -> dict:
            """Build the reminder of a competition's open attendance.

            Args:
                _user: The user to write to, not needed.
                competition: The competition.

            Returns:
                The notification.
            """
            return {
                "title": _("Attendance still open"),
                "body": _("Please confirm the attendance at %(event)s on %(date)s.")
                % {"event": competition.event.name, "date": _when(competition)},
                "url": ATTENDANCE_URL.format(pk=competition.pk),
                "tag": f"attendance-{competition.pk}",
            }

        count += notify([users.get(competition.head_referee_user)], ATTENDANCE, message)
    return count


def _week(today: date) -> tuple:
    """The start of this week's Monday and of the next, in local time."""
    monday = today - timedelta(days=today.weekday())
    start = timezone.make_aware(datetime.combine(monday, time.min))
    return start, start + timedelta(days=7)


def weekly_invitations(today: date | None = None, part: int | None = None) -> int:
    """Tell referees which competitions of this week they are invited to.

    Each referee gets one notification.

    Args:
        today: The date in the local time zone. Defaults to today.
        part: Only notify the referees of this batch (see WEEKLY_BATCHES and
            batch). Defaults to all.

    Returns:
        The number of referees notified.
    """
    start, end = _week(today or timezone.localdate())
    applications = (
        Application.objects.filter(
            status=Application.Status.INVITED,
            competition__start__gte=start,
            competition__start__lt=end,
            competition__event__status__gte=Event.Status.ACTIVE,
            user__user__is_active=True,
        )
        .select_related("competition__event", "user__user__account")
        .order_by("competition__start", "competition__pk")
    )
    by_user = defaultdict(list)
    users = {}
    for application in applications:
        user = application.user.user
        if part is not None and batch(user.pk, WEEKLY_BATCHES) != part:
            continue
        users[user.pk] = user
        by_user[user.pk].append(application.competition)

    def message(user: User) -> dict:
        competitions = by_user[user.pk]
        return {
            "title": _("Your competitions this week"),
            "body": ngettext(
                "You are invited to %(count)d competition this week:",
                "You are invited to %(count)d competitions this week:",
                len(competitions),
            )
            % {"count": len(competitions)},
            "lines": [
                _("%(event)s on %(date)s")
                % {"event": competition.event.name, "date": _when(competition)}
                for competition in competitions
            ],
            "url": APPLICATIONS_URL,
            "tag": "weekly-invitations",
        }

    return notify(users.values(), WEEKLY_INVITATIONS, message)


def invitations_due(today: date | None = None) -> int:
    """Remind invitors of competitions whose invitation is not sent yet.

    The competitions start in 14 or 7 days (see INVITATION_REMINDER_DAYS).

    Args:
        today: The date in the local time zone. Defaults to today.

    Returns:
        The number of reminders.
    """
    today = today or timezone.localdate()
    sent = Invitation.objects.filter(competition=OuterRef("pk"), sent__isnull=False)
    count = 0
    for days in INVITATION_REMINDER_DAYS:
        start = timezone.make_aware(
            datetime.combine(today + timedelta(days=days), time.min)
        )
        competitions = (
            Competition.objects.filter(
                start__gte=start,
                start__lt=start + timedelta(days=1),
                event__status__gte=Event.Status.ACTIVE,
            )
            .exclude(Exists(sent))
            .select_related("event", "invitor__user__account")
            .order_by("start", "pk")
        )
        for competition in competitions:

            def message(
                _user: User, competition: Competition = competition, days: int = days
            ) -> dict:
                """Build the reminder of an invitation that is not sent yet.

                Args:
                    _user: The user to write to, not needed.
                    competition: The competition.
                    days: How many days until it starts.

                Returns:
                    The notification.
                """
                return {
                    "title": _("Invitation not sent yet"),
                    "body": _(
                        "%(event)s on %(date)s starts in %(days)d days, and its "
                        "invitation is not sent yet."
                    )
                    % {
                        "event": competition.event.name,
                        "date": _when(competition),
                        "days": days,
                    },
                    "url": INVITATION_URL.format(pk=competition.pk),
                    "tag": f"invitation-due-{competition.pk}",
                }

            count += notify([competition.invitor.user], DUE_INVITATIONS, message)
    return count


def expenses_requested(expenses: Iterable[Expense]) -> int:
    """Ask referees to confirm their expenses of an event.

    Args:
        expenses: The rows asked, with `referee.user` and `event` loaded.

    Returns:
        The number of users notified.
    """
    by_user = {e.referee.user_id: e for e in expenses}

    def message(user: User) -> dict:
        """Build the request to confirm the expenses of the user's event."""
        expense = by_user[user.pk]
        return {
            "title": _("Please confirm your expenses"),
            "body": _("Please check and confirm your expenses for %(event)s.")
            % {"event": expense.event.name},
            "url": EXPENSES_URL.format(pk=expense.event_id),
            "tag": f"expenses-{expense.event_id}",
        }

    users = [expense.referee.user for expense in by_user.values()]
    return notify(users, EXPENSES, message)


def expense_managers(event: Event) -> list[User]:
    """The invitors and the head referees of the competitions of the event."""
    competitions = with_head_referee_user(
        Competition.objects.filter(event=event).select_related("invitor__user")
    )
    users = {c.invitor.user_id: c.invitor.user for c in competitions}
    head_ids = {c.head_referee_user for c in competitions if c.head_referee_user}
    users.update(User.objects.in_bulk(head_ids - users.keys()))
    return list(users.values())


def expenses_changed(expense: Expense) -> int:
    """Tell the head referees and invitors that a referee changed their expenses.

    Args:
        expense: The row, with `referee` and `event` loaded.

    Returns:
        The number of users notified.
    """

    def message(_user: User) -> dict:
        """Build the notice that a change awaits confirmation."""
        return {
            "title": _("Expenses changed"),
            "body": _("%(name)s changed their expenses for %(event)s.")
            % {"name": expense.referee.name, "event": expense.event.name},
            "url": EXPENSE_SHEET_URL.format(pk=expense.event_id),
            "tag": f"expenses-changed-{expense.event_id}",
        }

    return notify(expense_managers(expense.event), EXPENSES_REVIEW, message)


def shop_order_placed(number: int, by: User) -> int:
    """Tell those who process orders that one was placed.

    Args:
        number: The number of the order.
        by: Who placed it, who is not told.

    Returns:
        The number of users notified.
    """
    chosen = User.objects.filter(notifications__key=SHOP_ORDERS).distinct()

    def message(_user: User) -> dict:
        """Build the notice of a new order."""
        return {
            "title": _("New shop order"),
            "body": _("%(name)s placed order %(number)s.")
            % {"name": display_name(by), "number": number},
            "url": SHOP_ORDERS_URL,
            "tag": f"shop-order-{number}",
        }

    return notify(chosen.exclude(pk=by.pk), SHOP_ORDERS, message)
